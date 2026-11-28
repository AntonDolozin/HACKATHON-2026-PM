<<<<<<< HEAD
"""Schema-agnostic dataset loading, cleaning and statistical noise reduction."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

=======
"""Statistics entry point with shared contracts; CSV preparation is work in progress."""
import pandas as pd
>>>>>>> 472bc7f82152d245cd3663c78aa7d3fc9d86e6c2
import numpy as np
import pandas as pd


NUMERIC_PARSE_RATIO = 0.95  
MAX_MISSING_FRACTION = 0.6  
MIN_ROW_COMPLETENESS = 0.5  
MIN_ROWS = 50 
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


def _infer_dtypes(data: pd.DataFrame, report: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
    """Coerce columns to numeric or string based on content, not column names.

    A column becomes numeric when at least ``NUMERIC_PARSE_RATIO`` of its values
    parse as numbers; values that still fail become NaN so they cannot poison
    downstream means or correlations. All other columns are normalised to
    trimmed strings with empty cells set to missing.

    Returns the frame plus the list of numeric columns detected.
    """
    numeric_columns: list[str] = []
    for column in data.columns:
        series = data[column]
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

    No column is treated specially. For each column with missing values, the
    strongest available grouping column is used to compute group medians
    (numeric) or modes (categorical). Groups smaller than ``MIN_GROUP_SIZE``
    are ignored because their statistics are themselves noise, and any
    remaining gaps are filled with the column's global median/mode.
    """
    for column in data.columns:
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

    Raises:
        FileNotFoundError: The dataset does not exist.
        DataQualityError: The file is empty, unparseable, too small, too sparse,
            or missing a required column.
    """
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

    # 9. Zero-variance and all-missing columns yield NaN correlations; drop them.
    unusable = [
        column
        for column in data.columns
        if data[column].notna().sum() == 0 or data[column].nunique(dropna=True) <= 1
    ]
    if unusable:
        data = data.drop(columns=unusable)
        report["zero_variance_columns"].extend(unusable)
    if data.shape[1] == 0:
        raise DataQualityError("No columns with variation remain after cleaning")

    # 10. Minimum-size safeguard.
    data = data.dropna(how="all").reset_index(drop=True)
    if len(data) < MIN_ROWS:
        raise DataQualityError(
            f"Only {len(data)} usable rows remain; at least {MIN_ROWS} are required"
        )

    report["rows_out"], report["columns_out"] = data.shape
    report["dtypes"] = {column: str(dtype) for column, dtype in data.dtypes.items()}
    if report["dropped_columns"] or report["zero_variance_columns"]:
        logger.warning(
            "Dropped unusable columns: %s",
            report["dropped_columns"] + report["zero_variance_columns"],
        )

    if return_report:
        return data, report
    return data


def calculate_correlation(data:pd.DataFrame):

    corr_matrix_pearson = data.corr(numeric_only=True, method ='pearson')
    corr_matrix_kendall = data.corr(numeric_only=True, method ='kendall')
    corr_matrix_spearman = data.corr(numeric_only=True,  method="spearman")

    return corr_matrix_pearson, corr_matrix_kendall, corr_matrix_spearman

from analytics_service.models import AnalysisData, StatisticsResult


<<<<<<< HEAD






def run(data: dict) -> dict:

=======
def read_dataset(path: str) -> dict:
    data = pd.read_csv(path)
    data = data.dropna(how=all)
    return data.to_dict()


# def calculate_correlation(data:)
>>>>>>> 472bc7f82152d245cd3663c78aa7d3fc9d86e6c2


def run(data: AnalysisData) -> StatisticsResult:
    raise NotImplementedError("Statistics calculation is not implemented.")
