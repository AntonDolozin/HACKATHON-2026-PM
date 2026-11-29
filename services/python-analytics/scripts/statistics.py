
"""Statistics entry point: dataset preparation and evidence-based observations.

``read_dataset`` cleans and denoises arbitrary CSV tables. ``calculate_correlation``
and ``calculate_descriptive_statistics`` turn a typed ``AnalysisData`` request
into observations that cite the evidence they came from, so diagnosis and the
UI can trace every number back to a source record.
"""
from __future__ import annotations

import logging
import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from analytics_service.models import AnalysisData, StatisticsResult
from analytics_service.models.results import (
    DataQuality,
    Observation,
    QualityIssue,
    ResultMeta,
    SourceSummary,
    TimeRange,
    TimelineEntry,
)
from .finance import facts
from .quality import duplicate_ids as content_duplicate_ids
from analytics_service.tabular import has_real_time, normalize

logger = logging.getLogger(__name__)



NUMERIC_PARSE_RATIO = 0.95  
MAX_MISSING_FRACTION = 0.6  
MIN_ROW_COMPLETENESS = 0.5  
MIN_ROWS = 1
MIN_ROWS_FOR_WINSOR = 20 

# Conditional imputation: fill from the most informative partitioning column
# (a low-cardinality group or a quantile bin) before falling back to the
# global median/mode. This generalises "impute by related feature" to any
# schema without naming a single column.
MAX_IMPUTE_GROUPS = 50
MAX_IMPUTE_BINS = 5
MIN_GROUP_SIZE = 10
MAX_IMPUTE_HELPERS = 3
MIN_ASSOCIATION = 0.1  # helpers weaker than this are ignored as noise
MIN_ROWS_FOR_ASSOCIATION = 30

# Winsorising clips tails rather than deleting rows, so strong noise is removed
# without discarding observations. Binary and categorical columns are skipped.
WINSOR_LIMITS: tuple[float, float] = (0.005, 0.995)

# Correlations are reported as observations, so they need enough shared data to
# stop being noise. Incident-sized requests carry only a handful of records, and
# a coefficient below MIN_STRENGTH is indistinguishable from chance there.
MIN_PAIRS = 5
MIN_STRENGTH = 0.3
MAX_CORRELATIONS = 20
# Categorical columns carry signal that Pearson's r cannot express, so they are
# measured with Cramer's V. A level seen fewer than this often is merged into
# "_other"; below it a level's mean is noise and V would reward the noise.
MIN_V_LEVEL = 5
MAX_V_LEVELS = 50
MIN_ANOMALY_POINTS = 5
IQR_OUTLIER_MULTIPLIER = 1.5
MAX_ANOMALIES = 20
MAX_TEMPORAL_CHANGES = 20

BoundsSpec = Mapping[str, tuple[float | None, float | None]]


class DataQualityError(ValueError):
    """Raised when a dataset is empty, too small or too incomplete to analyse."""


def _empty_report(path: Path) -> dict[str, Any]:
    return {
        "source": str(path),
        "rows_in": 0,
        "rows_out": 0,
        "columns_in": 0,
        "columns_out": 0,
        "duplicates_removed": 0,
        "duplicate_rows_after_processing": 0,
        "empty_rows_removed": 0,
        "rows_dropped_incomplete": 0,
        "rows_dropped_out_of_bounds": 0,
        "missing_fraction_in": {},
        "dtypes": {},
        "imputed": {},
        "values_coerced_to_missing": {},
        "winsorised": {},
        "dropped_columns": [],
        "zero_variance_columns": [],
    }


def _numeric_parse_ratio(series: pd.Series) -> float:
    """Share of non-blank values that parse as numbers."""
    non_blank = series.astype("string").str.strip().replace("", pd.NA).dropna()
    if non_blank.empty:
        return 0.0
    parsed = pd.to_numeric(non_blank, errors="coerce")
    return float(parsed.notna().mean())


def _is_timestamp_column(column: str) -> bool:
    """Recognize common date/time field labels before numeric inference."""
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", column)
    tokens = set(re.split(r"[^a-z0-9]+", words.lower()))
    return bool({"timestamp", "datetime", "date"} & tokens)


def _infer_dtypes(data: pd.DataFrame, report: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
    """Coerce columns to numeric or string based on content, not column names.

    Date/time columns are parsed as UTC datetimes first, with empty and invalid
    values set to ``NaT``. Other columns become numeric when at least
    ``NUMERIC_PARSE_RATIO`` of their values parse as numbers; values that still
    fail become NaN. Remaining columns are trimmed strings with empty cells set
    to missing.

    Returns the frame plus the list of numeric columns detected.
    """
    numeric_columns: list[str] = []
    for column in data.columns:
        series = data[column]
        if _is_timestamp_column(str(column)):
            text = series.astype("string").str.strip().replace("", pd.NA)
            parsed = pd.to_datetime(text, errors="coerce", utc=True, format="mixed")
            coerced = int((parsed.isna() & text.notna()).sum())
            data[column] = parsed
            if coerced:
                report["values_coerced_to_missing"][column] = coerced
                logger.warning(
                    "%s: %d invalid timestamps were coerced to missing",
                    column,
                    coerced,
                )
            continue
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            numeric_columns.append(column)
            continue
        if pd.api.types.is_bool_dtype(series):
            data[column] = series.astype(float)
            numeric_columns.append(column)
            continue

        ratio = _numeric_parse_ratio(series)
        if ratio >= NUMERIC_PARSE_RATIO:
            parsed = pd.to_numeric(series.astype("string").str.strip(), errors="coerce")
            coerced = int((parsed.isna() & series.notna()).sum())
            data[column] = parsed
            numeric_columns.append(column)
            if coerced:
                report["values_coerced_to_missing"][column] = coerced
                logger.warning(
                    "%s: %d unparseable values were coerced to missing",
                    column,
                    coerced,
                )
        else:
            text = series.astype("string").str.strip()
            data[column] = text.replace("", pd.NA)

    # Infinities would poison means, correlations and model inputs.
    if numeric_columns:
        data[numeric_columns] = data[numeric_columns].replace([np.inf, -np.inf], np.nan)
    return data, numeric_columns


def _is_binary(series: pd.Series) -> bool:
    """True when a numeric column holds at most two distinct values."""
    return series.nunique(dropna=True) <= 2


def _association(series: pd.Series, key: pd.Series, numeric: bool) -> float:
    """Strength of the relationship between a helper key and observed values.

    Uses a correlation ratio (eta) for numeric targets and the normalised
    mutual information between the two groupings for categorical targets. Both
    fall in ``[0, 1]``; a value near zero means the helper carries no signal,
    so imputing from it would inject noise instead of information.
    """
    frame = pd.DataFrame({"value": series, "key": key}).dropna()
    if len(frame) < MIN_ROWS_FOR_ASSOCIATION or frame["key"].nunique() < 2:
        return 0.0

    if numeric:
        overall = frame["value"].var(ddof=0)
        if not np.isfinite(overall) or overall <= 0:
            return 0.0
        grouped = frame.groupby("key", observed=True)["value"]
        weights = grouped.size() / len(frame)
        between = float((weights * (grouped.mean() - frame["value"].mean()) ** 2).sum())
        return float(np.sqrt(min(max(between / overall, 0.0), 1.0)))

    observed = frame["value"].astype("object")
    keys = frame["key"].astype("object")
    p_val = observed.value_counts(normalize=True)
    if p_val.size < 2:
        return 0.0
    p_key = keys.value_counts(normalize=True)

    eps = 1e-12
    counts = (
        pd.DataFrame({"value": observed, "key": keys})
        .value_counts(normalize=True)
        .reset_index(name="p")
    )
    merged = counts.merge(
        p_key.rename("p_key").reset_index(), on="key", how="left"
    ).merge(p_val.rename("p_val").reset_index(), on="value", how="left")
    mutual = float(
        (
            merged["p"]
            * np.log(merged["p"] / (merged["p_key"] * merged["p_val"] + eps))
        ).sum()
    )
    h_val = float(-(p_val * np.log(p_val + eps)).sum())
    if h_val <= 0:
        return 0.0
    return float(min(max(mutual / h_val, 0.0), 1.0))


def _candidate_helpers(
    data: pd.DataFrame,
    column: str,
    numeric_columns: list[str],
) -> list[str]:
    """Rank other columns as useful predictors for ``column`` by association.

    Only columns whose measured relationship with ``column`` reaches
    ``MIN_ASSOCIATION`` are considered; the rest would add noise rather than
    information. Ties are broken by preferring fewer groups (more observations
    per group, so more stable statistics). Binary columns are ranked last
    because a binary field is often a label and grouping on it would leak it
    into other features. Identifier-like and mostly-empty columns are skipped.
    """
    is_numeric = column in numeric_columns
    observed = data.loc[data[column].notna(), column]
    if observed.nunique() < 2:
        return []

    scored: list[tuple[float, int, str]] = []
    for other in data.columns:
        if other == column:
            continue
        series = data[other]
        if series.isna().mean() > MAX_MISSING_FRACTION:
            continue
        distinct = int(series.nunique(dropna=True))
        if distinct < 2 or distinct >= len(data) * 0.9:
            continue  # constant or effectively an identifier

        key = _group_key(data, other, numeric_columns)
        if key is None:
            continue
        strength = _association(
            data.loc[data[column].notna(), column],
            key[data[column].notna()],
            is_numeric,
        )
        if strength < MIN_ASSOCIATION:
            continue
        if other in numeric_columns and _is_binary(series):
            strength -= 1.0  # deprioritise likely labels without excluding them
        scored.append((-strength, distinct, other))

    scored.sort()
    return [name for _, _, name in scored]


def _group_key(
    data: pd.DataFrame,
    helper: str,
    numeric_columns: list[str],
) -> pd.Series | None:
    """Turn a helper column into a grouping key, binning numerics if needed."""
    series = data[helper]
    distinct = series.nunique(dropna=True)
    if helper in numeric_columns and distinct > MAX_IMPUTE_GROUPS:
        binned = pd.qcut(series, q=MAX_IMPUTE_BINS, duplicates="drop")
        if binned.nunique(dropna=True) < 2:
            return None
        return binned
    return series


def _impute(data: pd.DataFrame, numeric_columns: list[str], report: dict[str, Any]) -> pd.DataFrame:
    """Fill gaps: conditional group statistics first, global fallback second.

    For each non-temporal column with missing values, the strongest available
    grouping column is used to compute group medians (numeric) or modes
    (categorical). Groups smaller than ``MIN_GROUP_SIZE`` are ignored because
    their statistics are themselves noise, and remaining gaps use the global
    median/mode. Missing timestamps remain missing rather than being invented.
    """
    for column in data.columns:
        if pd.api.types.is_datetime64_any_dtype(data[column]):
            continue
        missing = data[column].isna()
        if not missing.any():
            continue

        filled = 0
        is_numeric = column in numeric_columns

        available = data.loc[~missing, column]
        if not available.empty:
            for helper in _candidate_helpers(data, column, numeric_columns)[:MAX_IMPUTE_HELPERS]:
                key = _group_key(data, helper, numeric_columns)
                if key is None:
                    continue
                grouped = available.groupby(key[~missing].astype("object"), observed=True)
                if is_numeric:
                    statistics = grouped.median()
                else:
                    statistics = grouped.agg(
                        lambda values: values.mode().iloc[0] if not values.mode().empty else pd.NA
                    )
                sizes = grouped.size()
                statistics = statistics.where(sizes >= MIN_GROUP_SIZE)
                statistics = statistics.dropna()
                if statistics.empty:
                    continue

                target_keys = key[missing].astype("object")
                mapped = target_keys.map(statistics)
                newly_filled = mapped.notna()
                if newly_filled.any():
                    index = mapped.index[newly_filled]
                    data.loc[index, column] = mapped.loc[index].astype(
                        data[column].dtype
                    )
                    filled += int(newly_filled.sum())
                if not data[column].isna().any():
                    break

        still_missing = int(data[column].isna().sum())
        if still_missing:
            if is_numeric:
                fallback = data[column].median()
            else:
                mode = data[column].mode(dropna=True)
                fallback = mode.iloc[0] if not mode.empty else pd.NA
            if pd.notna(fallback):
                data[column] = data[column].fillna(fallback)
                filled += still_missing - int(data[column].isna().sum())

        if filled:
            report["imputed"][column] = filled

    return data


def _reduced_noise(
    data: pd.DataFrame,
    numeric_columns: list[str],
    report: dict[str, Any],
    limits: tuple[float, float] = WINSOR_LIMITS,
) -> pd.DataFrame:
    """Winsorise every continuous numeric column to robust quantiles.

    Binary/categorical codes are left untouched because clipping them would
    corrupt their meaning. Columns with too few values or no spread are skipped.
    """
    low_q, high_q = limits
    for column in numeric_columns:
        series = data[column].dropna()
        if len(series) < MIN_ROWS_FOR_WINSOR or _is_binary(series):
            continue
        lower, upper = series.quantile(low_q), series.quantile(high_q)
        if not np.isfinite(lower) or not np.isfinite(upper) or lower >= upper:
            continue
        clipped = series.clip(lower, upper)
        changed = int((series != clipped).sum())
        if changed:
            data[column] = data[column].clip(lower, upper)
            report["winsorised"][column] = changed
    return data


def read_dataset(
    path: str | Path,
    *,
    bounds: BoundsSpec | None = None,
    required_columns: tuple[str, ...] | list[str] | None = None,
    impute: bool = True,
    winsorise: bool = True,
    winsor_limits: tuple[float, float] = WINSOR_LIMITS,
    drop_duplicates: bool = True,
    return_report: bool = False,
    min_rows: int = MIN_ROWS,
) -> pd.DataFrame | tuple[pd.DataFrame, dict[str, Any]]:
    """Load, clean and denoise a tabular CSV dataset of any schema.

    No column name is hard-coded: dtypes are inferred from content, grouping
    keys for imputation are chosen by cardinality, and noise is reduced on
    every continuous column. Domain rules are opt-in through ``bounds`` and
    ``required_columns``.

    Pipeline:
      1. Validate the file, strip column-name whitespace, reject unusable frames.
      2. Infer dtypes from content; unparseable values and infinities become NaN.
      3. Drop fully empty rows, then exact duplicates.
      4. Validate opt-in ``required_columns``; apply opt-in per-column ``bounds``.
      5. Drop columns that are missing too much to be informative.
      6. Drop rows too incomplete to be trustworthy.
      7. Impute gaps (conditional group statistics, then global median/mode).
      8. Winsorise continuous columns to suppress statistical noise.
      9. Drop zero-variance and all-missing columns, which break correlations.
     10. Enforce a minimum usable sample size.

    Args:
        path: CSV file to load.
        bounds: Optional ``{column: (lower, upper)}`` plausibility limits. Values
            outside a bound are treated as data-entry errors and the rows are
            dropped. ``None`` for either side means unbounded. Columns absent
            from the data are ignored, so one spec can serve many datasets.
        required_columns: Optional columns that must be present and sufficiently
            populated; a missing or too-sparse one raises ``DataQualityError``.
        impute: Fill missing values when True.
        winsorise: Clip outliers on continuous columns when True.
        winsor_limits: ``(lower, upper)`` quantiles used for clipping, e.g.
            ``(0.01, 0.99)`` for stronger noise reduction or ``(0.0, 1.0)``
            for none. Defaults to ``(0.005, 0.995)``.
        drop_duplicates: Remove exact duplicate rows when True.
        return_report: Return ``(data, report)`` instead of just ``data``.
        min_rows: Positive ingestion minimum (default 1); statistical inference
            applies its own stricter, sample-aware checks.

    Raises:
        FileNotFoundError: The dataset does not exist.
        DataQualityError: The file is empty, unparseable, too small, too sparse,
            or missing a required column.
    """
    if isinstance(min_rows, bool) or not isinstance(min_rows, int) or min_rows < 1:
        raise ValueError("min_rows must be a positive integer")
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Dataset not found: {source}")

    report = _empty_report(source)
    try:
        data = pd.read_csv(source)
    except pd.errors.EmptyDataError as exc:
        raise DataQualityError(f"Dataset is empty: {source}") from exc
    except pd.errors.ParserError as exc:
        raise DataQualityError(f"Dataset could not be parsed: {source}") from exc

    # 1. Column names may carry stray whitespace from manual exports.
    data.columns = [str(column).strip() for column in data.columns]
    data = data.loc[:, [column for column in data.columns if column]]
    report["rows_in"], report["columns_in"] = data.shape
    if data.empty or data.shape[1] == 0:
        raise DataQualityError(f"Dataset has no usable rows or columns: {source}")

    # 2. Schema-agnostic dtype inference.
    data, numeric_columns = _infer_dtypes(data, report)

    # 3. Empty rows, then duplicates among complete records only. pandas treats
    #    NaN as equal, so deduplicating rows that contain gaps would discard
    #    distinct records that merely share a missing-value pattern.
    before = len(data)
    data = data.dropna(how="all")
    report["empty_rows_removed"] = before - len(data)

    if drop_duplicates:
        complete = data.notna().all(axis=1)
        duplicates = pd.Series(False, index=data.index)
        if complete.any():
            duplicates.loc[complete] = data.loc[complete].duplicated()
        report["duplicates_removed"] = int(duplicates.sum())
        data = data.loc[~duplicates]

    # 4. Opt-in domain validation.
    if required_columns:
        absent = [column for column in required_columns if column not in data.columns]
        if absent:
            raise DataQualityError(
                "Dataset is missing required column(s): " + ", ".join(absent)
            )
        sparse_required = [
            column
            for column in required_columns
            if data[column].isna().mean() > MAX_MISSING_FRACTION
        ]
        if sparse_required:
            raise DataQualityError(
                "Too much missing data in required column(s): "
                + ", ".join(sparse_required)
            )

    if bounds:
        out_of_bounds = pd.Series(False, index=data.index)
        for column, (lower, upper) in bounds.items():
            if column not in data.columns:
                continue
            values = pd.to_numeric(data[column], errors="coerce")
            if lower is not None:
                out_of_bounds |= values.notna() & (values < lower)
            if upper is not None:
                out_of_bounds |= values.notna() & (values > upper)
        report["rows_dropped_out_of_bounds"] = int(out_of_bounds.sum())
        data = data.loc[~out_of_bounds]

    report["missing_fraction_in"] = {
        column: round(float(data[column].isna().mean()), 4)
        for column in data.columns
        if data[column].isna().any()
    }

    # 5. Incomplete-data safeguard: drop columns that are mostly empty.
    sparse_columns = [
        column
        for column in data.columns
        if data[column].isna().mean() > MAX_MISSING_FRACTION
    ]
    if sparse_columns:
        data = data.drop(columns=sparse_columns)
        report["dropped_columns"].extend(sparse_columns)
        numeric_columns = [c for c in numeric_columns if c in data.columns]
    if data.shape[1] == 0:
        raise DataQualityError("No usable columns remain after removing sparse ones")

    # 6. Incomplete-data safeguard: drop rows missing most of their fields.
    completeness = 1.0 - data.isna().mean(axis=1)
    too_incomplete = completeness < MIN_ROW_COMPLETENESS
    report["rows_dropped_incomplete"] = int(too_incomplete.sum())
    data = data.loc[~too_incomplete]

    # 7. Imputation.
    if impute:
        data = _impute(data, numeric_columns, report)

    # 8. Noise suppression on every continuous column.
    if winsorise:
        data = _reduced_noise(data, numeric_columns, report, winsor_limits)

    # Imputation and winsorising assign deterministic values, so distinct rows
    # can become identical without being duplicates of each other. Deleting
    # them would silently discard real observations (and disproportionately
    # those that had gaps), which biases every statistic. The count is reported
    # for transparency but no rows are removed here.
    if drop_duplicates:
        report["duplicate_rows_after_processing"] = int(data.duplicated().sum())

    # 9. Keep constants in small/descriptive tables instead of deleting their
    # only usable information. Inference separately checks for variation.
    empty_columns = [c for c in data if data[c].notna().sum() == 0]
    constants = [c for c in data if c not in empty_columns and data[c].nunique(dropna=True) <= 1]
    report["zero_variance_columns"].extend(constants)
    unusable = empty_columns + (constants if len(data) >= 60 and len(constants)+len(empty_columns) < len(data.columns) else [])
    if unusable:
        data = data.drop(columns=unusable)
    if data.shape[1] == 0:
        raise DataQualityError("No usable columns remain after cleaning")

    # 10. Ingestion size is separate from inferential sample requirements.
    data = data.dropna(how="all").reset_index(drop=True)
    if len(data) < min_rows:
        raise DataQualityError(
            f"Only {len(data)} usable rows remain; at least {min_rows} are required"
        )
    report["analysis_mode"] = ("descriptive" if len(data) < 5 or data.nunique(dropna=True).max() <= 1
                               else "small_sample" if len(data) < 60 else "standard")
    report["sample_size_warning"] = ("Small sample: inferential findings require exact/permutation checks; no independent confirmation is available."
                                      if len(data) < 60 else None)

    report["rows_out"], report["columns_out"] = data.shape
    report["dtypes"] = {column: str(dtype) for column, dtype in data.dtypes.items()}

    if return_report:
        return data, report
    return data


class _MetricPoint:
    """One numeric reading with the evidence needed to cite it later."""

    __slots__ = ("evidence_id", "source", "component", "timestamp", "entity_id")

    def __init__(
        self,
        evidence_id: str,
        source: str,
        component: str | None,
        timestamp: datetime,
        entity_id: str | None = None,
    ):
        self.evidence_id = evidence_id
        self.source = source
        self.component = component
        self.timestamp = timestamp
        self.entity_id = entity_id


# "p95 response time rose to 900 ms" -> ("p95 response time", 900.0). Only a
# label immediately followed by a number is treated as a metric, so prose that
# merely contains digits does not invent columns.
_METRIC_MENTION = re.compile(
    r"(?P<label>[A-Za-z][A-Za-z0-9 ._/-]*?)\s*"
    r"(?:=|:|was|is|to|at|of|reached|hit|rose to|increased to|dropped to)\s*"
    r"(?P<value>-?\d+(?:[.,]\d+)?)\s*(?P<unit>%|ms|s|mb|gb|kb|rps|qps)?",
    re.IGNORECASE,
)

# Sentences join mentions with conjunctions, which would otherwise be absorbed
# into the following label ("... and error rate").
_LEADING_CONNECTIVE = re.compile(
    r"^(?:and|or|but|while|with|then|as|so|plus|also|where|which|that)\s+",
    re.IGNORECASE,
)


def _column_label(key: str) -> str:
    """Readable metric name for a record field such as ``responseTimeMs``."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|_", " ", key).strip()
    return re.sub(r"\s+", " ", spaced).lower() or key


def _record_metrics(records: Sequence[Any]) -> dict[str, dict[str, float]]:
    """Numeric, finite record fields grouped by record id, keyed by label."""
    metrics: dict[str, dict[str, float]] = {}
    for record in records:
        values: dict[str, float] = {}
        for key, value in (record.model_extra or {}).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if isinstance(value, float) and not math.isfinite(value):
                continue
            values[_column_label(key)] = float(value)
        if values:
            metrics[record.id] = values
    return metrics


def _observation_metrics(observations: Sequence[Any]) -> dict[str, dict[str, float]]:
    """Numeric mentions parsed from free-text evidence observations.

    Source records carry typed columns; standalone evidence carries prose. The
    numbers in that prose are extracted so both shapes feed the same matrix.
    """
    metrics: dict[str, dict[str, float]] = {}
    for item in observations:
        values: dict[str, float] = {}
        for match in _METRIC_MENTION.finditer(item.observation):
            label = re.sub(r"\s+", " ", match["label"].strip())
            label = _LEADING_CONNECTIVE.sub("", label).lower()
            if not label:
                continue
            number = float(match["value"].replace(",", "."))
            unit = (match["unit"] or "").lower()
            values[f"{label}{(' ' + unit) if unit else ''}"] = number
        if values:
            metrics[item.id] = values
    return metrics


def _metric_frame(data: AnalysisData) -> tuple[pd.DataFrame, dict[str, _MetricPoint]]:
    """Build a metric-per-column frame plus a citation map for every record."""
    frame, points, _ = _metric_tables(data)
    return frame, points


def _metric_tables(
    data: AnalysisData,
) -> tuple[pd.DataFrame, dict[str, _MetricPoint], pd.DataFrame]:
    """Numeric and text views of the same records, sharing rows and columns.

    ``tabular`` holds only the parsed numbers, which is what descriptive
    summaries, anomalies and temporal changes need. ``textual`` repeats those
    numeric cells and adds every non-numeric column, so a category such as
    ``Category`` is measured instead of silently dropped: row order is
    identical in both frames, so column labels can be compared across them.
    """
    rows: dict[str, dict[str, float]] = {}
    text: dict[str, dict[str, Any]] = {}
    points: dict[str, _MetricPoint] = {}
    for item in data.evidence:
        numbers = _observation_metrics([item]).get(item.id, {})
        rows[item.id] = numbers
        text[item.id] = dict(numbers)
        points[item.id] = _MetricPoint(
            item.id, item.source, item.component, item.timestamp
        )
    for source in data.sources:
        records = source.records
        by_id = {record.id: record for record in records}
        dataset = (source.description or "").startswith("dataset:")
        for record_id, values in _record_metrics(records).items():
            if dataset:
                values = _without_identifiers(values)
            rows[record_id] = values
            extra = by_id[record_id].model_extra or {}
            text[record_id] = {
                **values,
                **{key: value for key, value in extra.items()
                   if _column_label(key) not in values and _is_label_value(value)},
            }
            component = extra.get("component")
            points[record_id] = _MetricPoint(
                record_id,
                source.id,
                component if isinstance(component, str) else None,
                by_id[record_id].timestamp,
                by_id[record_id].entity_id,
            )
    keys = [key for key, values in text.items() if values]
    tabular = pd.DataFrame([rows.get(key, {}) for key in keys], index=keys)
    return tabular, {key: points[key] for key in keys}, pd.DataFrame(
        [text[key] for key in keys], index=keys
    )


def _is_identifier(name: str) -> bool:
    """True for a column that names a row instead of measuring it."""
    key = normalize(name)
    return (key in {"id", "company", "index", "client", "customer"}
            or key.startswith(("column_id", "column_entity", "column_timestamp", "unnamed"))
            or key.endswith("_id"))


def _without_identifiers(values: Mapping[str, float]) -> dict[str, float]:
    """Drop columns that name a row instead of measuring it."""
    return {key: value for key, value in values.items() if not _is_identifier(key)}


def _is_label_value(value: Any) -> bool:
    """True for a value that can be read as a category label."""
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (list, dict, tuple, set)):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    return str(value).strip() != ""


def _labels(series: pd.Series) -> pd.Series | None:
    """Category labels, or ``None`` when the column is not a usable grouping.

    Numeric columns reaching this point are class codes, counts or measurements
    already handled by the numeric pass, so only genuine text is grouped.
    """
    text = series.astype("string").str.strip().replace("", pd.NA).dropna()
    if len(text) < MIN_PAIRS:
        return None
    counts = text.value_counts()
    if not 2 <= len(counts) <= MAX_V_LEVELS:
        return None
    return text.where(text.map(counts) >= MIN_V_LEVEL, "_other")


def _cramers_v(x: pd.Series, y: pd.Series) -> tuple[float, int, bool]:
    """Bias-corrected Cramer's V plus the pair count and whether a merge happened."""
    pair = pd.DataFrame({"x": x, "y": y}).dropna()
    rows = len(pair)
    if rows < MIN_PAIRS:
        return 0.0, rows, False
    codes_x, uniques_x = pd.factorize(pair["x"], sort=True)
    codes_y, uniques_y = pd.factorize(pair["y"], sort=True)
    nx, ny = len(uniques_x), len(uniques_y)
    if nx < 2 or ny < 2:
        return 0.0, rows, False
    observed = pd.crosstab(codes_x, codes_y).to_numpy(dtype=float)
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / rows
    chi2 = float(
        np.divide((observed - expected) ** 2, expected,
                  out=np.zeros_like(expected), where=expected > 0).sum()
    )
    # Bergsma's bias correction: without it V is inflated for small tables.
    phi2 = max(0.0, chi2 / rows - (nx - 1) * (ny - 1) / max(1, rows - 1))
    denominator = min(nx - 1, ny - 1)
    merged = bool((x.dropna() == "_other").any() or (y.dropna() == "_other").any())
    return math.sqrt(phi2 / denominator), rows, merged


def _correlation_ratio(groups: pd.Series, values: pd.Series) -> tuple[float, int]:
    """Eta: how much of a measurement's spread a category accounts for.

    A category pairs with a number without any hand-picked ordering, so eta is
    the right measure for "does ``Category`` explain ``amount``". Eta is a
    magnitude only, so it carries no direction of its own.
    """
    pair = pd.DataFrame({"group": groups, "value": values}).dropna()
    rows = len(pair)
    if rows < MIN_PAIRS:
        return 0.0, rows
    overall = float(pair["value"].var(ddof=0))
    if not math.isfinite(overall) or overall <= 0:
        return 0.0, rows
    means = pair.groupby("group", observed=True)["value"].agg(["size", "mean"])
    between = float((means["size"] / rows * (means["mean"] - pair["value"].mean()) ** 2).sum())
    return math.sqrt(min(1.0, max(0.0, between / overall))), rows


def _describe(label_x: str, label_y: str, symbol: str, coefficient: float,
              pairs: int, merged: bool) -> str:
    direction = "moves with" if coefficient > 0 else "moves opposite to"
    relation = "strongly" if abs(coefficient) >= 0.7 else "moderately"
    if symbol == "V":
        link = "is associated with"
    elif symbol == "eta":
        link = "accounts for part of the spread in"
    else:
        link = f"{relation} {direction}"
    note = " Rare levels were merged as _other." if merged else ""
    if symbol == "eta":
        # Eta is a magnitude; a sign would claim a direction it cannot have.
        return (f"{label_x} {link} {label_y} across {pairs} records "
                f"(eta={coefficient:.2f}); this is an association, not causation.{note}")
    return (f"{label_x} {link} {label_y} across {pairs} records "
            f"({symbol}={coefficient:+.2f}); this is correlation, not causation.{note}")


def calculate_correlation(
    data: AnalysisData, method: str = "pearson"
) -> list[Observation]:
    """Report associations between columns in ``data`` as cited observations.

    Every column becomes either a numeric metric (a record field, or a number
    parsed from an evidence observation) or a category label, and every row
    keeps the ID of the evidence that supplied it. Numeric pairs are measured
    with Pearson's linear coefficient; a pair involving a category is measured
    with Cramer's V, because a text column has no linear coefficient at all.
    Reading only the numbers would drop whole columns: a table whose signal
    lives in ``Category`` or ``Type`` would look like it had a single
    characteristic to explain.

    Kendall and Spearman are not offered: they rank-order values and would
    produce confident-looking numbers from the handful of rows the
    incident-sized requests carry.

    Args:
        data: Typed request holding evidence and source records.
        method: Correlation method; only ``"pearson"`` is supported.

    Returns:
        Up to ``MAX_CORRELATIONS`` observations ordered by descending strength.
        Empty when there is not enough data to measure anything.
    """
    if method != "pearson":
        raise ValueError(f"Unsupported correlation method: {method}")
    datasets = [source for source in data.sources if (source.description or '').startswith('dataset:')]
    if datasets:
        from .pairwise import dataset_correlations
        measured = dataset_correlations(datasets)
        remaining = [source for source in data.sources if source not in datasets]
        if remaining or data.evidence:
            measured.extend(calculate_correlation(data.model_copy(update={'sources': remaining}), method))
        return measured
    frame, points, textual = _metric_tables(data)
    if textual.empty or textual.shape[1] < 2:
        return []

    correlation = frame.corr(method="pearson", min_periods=MIN_PAIRS)
    labels = {
        column: grouped
        for column in textual.columns
        if column not in frame.columns
        and not _is_identifier(column)
        and (grouped := _labels(textual[column])) is not None
    }
    measured: dict[tuple[str, str], tuple[float, int, bool]] = {}
    for label_x, label_y in combinations(textual.columns, 2):
        if label_x in labels and label_y in labels:
            coefficient, pairs, merged = _cramers_v(labels[label_x], labels[label_y])
        elif label_x in labels or label_y in labels:
            category, number = (
                (label_x, label_y) if label_x in labels else (label_y, label_x))
            if number not in frame.columns:
                continue
            coefficient, pairs = _correlation_ratio(
                labels[category], frame[number].reindex(textual.index))
            merged = False
            # Read the explainer first: a category accounts for a number's spread.
            label_x, label_y = category, number
        else:
            if label_x not in frame.columns or label_y not in frame.columns:
                continue
            coefficient = correlation.at[label_x, label_y]
            if coefficient is None or not np.isfinite(coefficient):
                continue
            pairs, merged = int(frame[[label_x, label_y]].dropna().shape[0]), False
        if pairs < MIN_PAIRS or abs(coefficient) < MIN_STRENGTH:
            continue
        measured[(label_x, label_y)] = (float(coefficient), pairs, merged)

    candidates = sorted(
        ((abs(coefficient), label_x, label_y) for (label_x, label_y), (coefficient, _, _) in measured.items()),
        reverse=True,
    )
    observations = []
    for _, label_x, label_y in candidates[:MAX_CORRELATIONS]:
        coefficient, pairs, merged = measured[(label_x, label_y)]
        symbol = ("V" if label_x in labels and label_y in labels
                  else "eta" if label_x in labels or label_y in labels else "r")
        cited = textual[[label_x, label_y]].dropna().index
        evidence_ids = list(dict.fromkeys(cited))
        components = {
            points[evidence_id].component
            for evidence_id in evidence_ids
            if points[evidence_id].component
        }
        observations.append(
            Observation(
                id=f"C{len(observations) + 1}",
                description=_describe(label_x, label_y, symbol, coefficient, pairs, merged),
                metric=f"{label_x}~{label_y}",
                value=round(coefficient, 3),
                strength=round(abs(coefficient), 3),
                evidence_ids=evidence_ids,
            )
        )
        if len(components) > 1:
            logger.info(
                "Correlation %s~%s spans components %s",
                label_x,
                label_y,
                sorted(components),
            )
    return observations


def calculate_anomalies(data: AnalysisData) -> list[Observation]:
    """Find repeated numeric readings outside a robust IQR-based range."""
    frame, points = _metric_frame(data)
    candidates: list[tuple[float, str, str, float, float, float, float]] = []
    for label in frame.columns:
        grouped: dict[str, list[tuple[str, float]]] = {}
        for evidence_id, value in frame[label].dropna().items():
            point = points[evidence_id]
            grouped.setdefault(point.source, []).append((evidence_id, float(value)))

        for readings in grouped.values():
            if len(readings) < MIN_ANOMALY_POINTS:
                continue
            values = pd.Series([value for _, value in readings])
            lower_quartile, upper_quartile = values.quantile([0.25, 0.75])
            median = float(values.median())
            spread = float(upper_quartile - lower_quartile)
            if spread > 0:
                lower = float(lower_quartile - IQR_OUTLIER_MULTIPLIER * spread)
                upper = float(upper_quartile + IQR_OUTLIER_MULTIPLIER * spread)
                outliers = [
                    (evidence_id, value)
                    for evidence_id, value in readings
                    if value < lower or value > upper
                ]
            else:
                modes = values.mode()
                baseline = float(modes.iloc[0])
                mode_count = int((values == baseline).sum())
                if mode_count < math.ceil(len(values) * 0.6):
                    continue
                lower = upper = baseline
                outliers = [
                    (evidence_id, value)
                    for evidence_id, value in readings
                    if value != baseline
                ]

            for evidence_id, value in outliers:
                scale = spread if spread > 0 else max(abs(median), 1.0)
                distance = abs(value - median) / scale
                candidates.append(
                    (distance, label, evidence_id, value, median, lower, upper)
                )

    candidates.sort(key=lambda candidate: (-candidate[0], candidate[1], candidate[2]))
    return [
        Observation(
            id=f"A{index}",
            kind="anomaly",
            statement=(
                f"{label} reading {value:.3f} is outside the expected range "
                f"{lower:.3f} to {upper:.3f} (median {median:.3f})."
            ),
            metric=label,
            value=round(value, 3),
            baseline=round(median, 3),
            evidence_ids=[evidence_id],
        )
        for index, (_, label, evidence_id, value, median, lower, upper)
        in enumerate(candidates[:MAX_ANOMALIES], start=1)
    ]


def calculate_temporal_changes(data: AnalysisData) -> list[Observation]:
    """Compare each metric's earliest and latest readings within a source/entity."""
    frame, points = _metric_frame(data)
    non_temporal = {source.id for source in data.sources if not has_real_time(source)}
    observations: list[Observation] = []
    for label in sorted(frame.columns):
        groups: dict[tuple[str, str | None], list[tuple[datetime, str, float]]] = {}
        for evidence_id, value in frame[label].dropna().items():
            point = points[evidence_id]
            if point.source in non_temporal:
                continue
            key = (point.source, point.entity_id)
            groups.setdefault(key, []).append((point.timestamp, evidence_id, float(value)))

        for (source, _), readings in sorted(
            groups.items(), key=lambda item: (item[0][0], item[0][1] or "")
        ):
            readings.sort(key=lambda reading: (reading[0], reading[1]))
            if len(readings) < 2:
                continue
            first_time, first_id, first_value = readings[0]
            last_time, last_id, last_value = readings[-1]
            if first_value == last_value:
                continue

            direction = "increased" if last_value > first_value else "decreased"
            observations.append(
                Observation(
                    id=f"T{len(observations) + 1}",
                    kind="temporal_order",
                    statement=(
                        f"{label} {direction} from {first_value:.3f} to "
                        f"{last_value:.3f} in {source} between "
                        f"{first_time.isoformat()} and {last_time.isoformat()}."
                    ),
                    metric=label,
                    value=round(last_value, 3),
                    baseline=round(first_value, 3),
                    evidence_ids=list(dict.fromkeys([first_id, last_id])),
                )
            )
    return observations[:MAX_TEMPORAL_CHANGES]


def calculate_descriptive_statistics(data: AnalysisData) -> list[Observation]:
    """Summarize each numeric metric as an evidence-backed observation.

    Metrics with fewer than two readings are omitted because they do not have
    enough data for a useful spread summary.
    """
    frame, _ = _metric_frame(data)
    observations: list[Observation] = []
    for label in sorted(frame.columns):
        values = frame[label].dropna().astype(float)
        if len(values) < 2:
            continue

        mean = float(values.mean())
        median = float(values.median())
        standard_deviation = float(values.std(ddof=0))
        minimum = float(values.min())
        maximum = float(values.max())
        evidence_ids = list(values.index)
        observations.append(
            Observation(
                id=f"S{len(observations) + 1}",
                description=(
                    f"{label} across {len(values)} records: mean={mean:.3f}, "
                    f"median={median:.3f}, population standard deviation="
                    f"{standard_deviation:.3f}, min={minimum:.3f}, max={maximum:.3f}."
                ),
                metric=label,
                value=round(mean, 3),
                evidence_ids=evidence_ids,
            )
        )
    return observations


def _source_quality_report(source: Any) -> tuple[dict[str, Any], list[str], float]:
    """Report missing and imputed optional fields without mutating source records."""
    records = source.records
    extras = [record.model_extra or {} for record in records]
    fields = sorted({field for values in extras for field in values})
    report = _empty_report(Path(source.id))
    report["rows_in"] = len(records)
    report["rows_out"] = len(records)

    optional_fields = fields.copy()
    if any(record.entity_id is not None for record in records):
        optional_fields.insert(0, "entity_id")

    missing_counts: dict[str, int] = {}
    if fields and records:
        frame = pd.DataFrame(extras, columns=fields)
        frame, numeric_columns = _infer_dtypes(frame, report)
        report["missing_fraction_in"] = {
            field: float(frame[field].isna().mean())
            for field in fields
            if frame[field].isna().any()
        }
        missing_counts = {
            field: int(frame[field].isna().sum())
            for field in fields
        }
        _impute(frame, numeric_columns, report)

    missing_fields = [field for field in fields if missing_counts.get(field, 0)]
    missing_count = sum(missing_counts.values())
    if "entity_id" in optional_fields:
        missing_entities = sum(record.entity_id is None for record in records)
        if missing_entities:
            missing_fields.insert(0, "entity_id")
            missing_count += missing_entities
    denominator = len(records) * len(optional_fields)
    missing_rate = missing_count / denominator if denominator else 0.0
    return report, missing_fields, missing_rate


def run(data: AnalysisData) -> StatisticsResult:
    """Build the typed statistics response for a validated analysis request."""
    input_count = len(data.evidence) + sum(len(source.records) for source in data.sources)
    report = _empty_report(Path(data.incident_id or "analysis"))
    report["rows_in"] = input_count
    report["rows_out"] = input_count

    observations = (
        calculate_anomalies(data)
        + calculate_temporal_changes(data)
        + calculate_correlation(data)
        + calculate_descriptive_statistics(data)
    )
    finance = facts(data)
    if finance["closures"]:
        observations.append(Observation(
            id="F1", kind="temporal_order", metric="account_closure_count",
            statement=f"{len(finance['closures'])} account closures are present in the supplied records; no historical baseline was supplied.",
            value=len(finance["closures"]),
            evidence_ids=[record["id"] for _, record in finance["closures"]],
        ))
    if finance["matches"]:
        count = len({match["entity"] for match in finance["matches"]})
        observations.append(Observation(
            id="F2", kind="lag", metric="matched_clients", value=count,
            statement=f"{count} distinct clients have a declined payment during gateway maintenance, a delivered notification, then closure within 24 hours.",
            evidence_ids=sorted({ref for match in finance["matches"] for ref in match["ids"]}),
        ))

    missing_fields: list[str] = []
    duplicate_ids: set[str] = set()
    duplicate_ids.update(content_duplicate_ids([
        item.model_dump(mode="python", by_alias=True) for item in data.evidence
    ]))
    seen_ids: set[str] = set()
    for item in [*data.evidence, *(record for source in data.sources for record in source.records)]:
        if item.id in seen_ids:
            duplicate_ids.add(item.id)
        seen_ids.add(item.id)

    issues: list[QualityIssue] = []
    source_summaries: list[SourceSummary] = []
    timeline: list[TimelineEntry] = []
    for item in data.evidence:
        timeline.append(
            TimelineEntry(
                timestamp=item.timestamp,
                description=item.observation,
                label=item.source,
                evidence_ids=[item.id],
            )
        )

    for source in data.sources:
        source_report, source_missing, missing_rate = _source_quality_report(source)
        real_time = has_real_time(source)
        if not real_time:
            issues.append(QualityIssue(source_id=source.id, severity='medium',
                description='Synthetic or invalid timestamps are contract placeholders. Timeline and temporal changes are suppressed for this source.'))
        missing_fields.extend(f"{source.id}.{field}" for field in source_missing)
        report["imputed"].update(
            {
                f"{source.id}.{field}": count
                for field, count in source_report["imputed"].items()
            }
        )

        issue_details = []
        if source_missing:
            issue_details.append(
                "Missing optional values in " + ", ".join(sorted(source_missing))
            )
        if source_report["values_coerced_to_missing"]:
            invalid = source_report["values_coerced_to_missing"]
            issue_details.append(
                "Invalid values treated as missing: "
                + ", ".join(f"{field} ({count})" for field, count in sorted(invalid.items()))
            )
        if source_report["imputed"]:
            issue_details.append(
                "Imputed for data-quality assessment: "
                + ", ".join(
                    f"{field} ({count})"
                    for field, count in sorted(source_report["imputed"].items())
                )
            )
        if issue_details:
            issue = QualityIssue(
                source_id=source.id,
                severity=(
                    "medium" if source_report["values_coerced_to_missing"] else "low"
                ),
                description=". ".join(issue_details) + ".",
            )
            issues.append(issue)
            observations.append(
                Observation(
                    id=f"Q{len(issues)}",
                    kind="data_quality",
                    statement=issue.description,
                    evidence_ids=[record.id for record in source.records],
                )
            )

        source_duplicates = content_duplicate_ids([
            record.model_dump(mode="python", by_alias=True, exclude_unset=True)
            for record in source.records
        ])
        duplicate_ids.update(source_duplicates)
        if source_duplicates:
            issues.append(QualityIssue(
                source_id=source.id, severity="medium",
                description="Repeated content under distinct IDs: " + ", ".join(source_duplicates)
                + ". Records are retained; they are not independent corroboration.",
            ))
        timestamps = [record.timestamp for record in source.records] if real_time else []
        source_summaries.append(
            SourceSummary(
                id=source.id,
                record_count=len(source.records),
                time_range=TimeRange(
                    from_=min(timestamps) if timestamps else None,
                    to=max(timestamps) if timestamps else None,
                ),
                duplicate_count=len(source_duplicates),
                missing_rate=missing_rate,
            )
        )
        for record in source.records:
            if not real_time:
                continue
            observation = (record.model_extra or {}).get("observation")
            timeline.append(
                TimelineEntry(
                    timestamp=record.timestamp,
                    description=observation if isinstance(observation, str) else None,
                    source_id=source.id,
                    label=source.name or source.id,
                    evidence_ids=[record.id],
                )
            )

    kind_order = {
        "anomaly": 0,
        "lag": 1,
        "group_difference": 2,
        "temporal_order": 3,
        "data_quality": 4,
        None: 5,
    }
    observations.sort(
        key=lambda observation: (
            kind_order[observation.kind],
            observation.metric or "",
            observation.id,
        )
    )
    # Keep the established C/S/A/T prefixes while guaranteeing unique IDs.
    used_ids: set[str] = set()
    for index, observation in enumerate(observations):
        candidate = observation.id
        suffix = 2
        while candidate in used_ids:
            candidate = f"{observation.id}-{suffix}"
            suffix += 1
        if candidate != observation.id:
            observations[index] = observation.model_copy(update={"id": candidate})
        used_ids.add(candidate)
    timeline.sort(key=lambda entry: entry.timestamp)
    return StatisticsResult(
        incident_id=data.incident_id,
        observations=observations,
        data_quality=DataQuality(
            input_count=report["rows_in"],
            missing_fields=sorted(set(missing_fields)),
            duplicate_ids=sorted(duplicate_ids),
            issues=issues,
        ),
        timeline=timeline,
        sources=source_summaries,
        meta=ResultMeta(mode="live", generated_at=datetime.now(timezone.utc)),
    )
