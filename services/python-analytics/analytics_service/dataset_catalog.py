"""Catalog and adapter for the local tabular datasets.

The incident contract is evidence-first: analysts send sources, records and
observations. Business datasets are ordinary CSV tables with arbitrary
schemas, so this module turns a bounded, deterministic sample of a table into
the same contract instead of pretending every file already has canonical
evidence columns.

Guarantees:

* only files discovered in the configured directory can be read (no path
  traversal, no arbitrary paths from the browser);
* content-hash sampling is deterministic and stratifies known class outcomes;
* reserved column names are mapped, numeric formats normalized and text kept;
* synthetic timestamps are transport placeholders; their use and invalid
  parsed-date counts are recorded in the source description;
* the serialized request stays under the same body limit as the HTTP API.

Parquet is listed when present but reported as unsupported: the runtime image
does not install a parquet engine.
"""
from __future__ import annotations

import csv
import json
import math
import re
import warnings
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .models import AnalysisRequest
from .settings import get_settings
from .tabular import normalize, numeric_values, is_numeric, target_kind, encode_dataset_metadata

DEFAULT_LIMIT = 300
MAX_LIMIT = 1000
MAX_ENVELOPE_BYTES = 900_000
MAX_TARGET_CLASSES = 50
# Every retained class needs enough rows for a group comparison. Proportional
# quotas starve a rare class in a large table (0.5% of 10 000 rows yields 1-2
# rows in a 300-row sample), which makes the outcome unusable downstream.
MIN_SAMPLED_CLASS = 5

SUPPORTED_SUFFIXES = {".csv": "csv", ".json": "json"}
LISTED_SUFFIXES = {**SUPPORTED_SUFFIXES, ".parquet": "parquet"}
MAX_JSON_BYTES = 8 * 1024 * 1024
_CACHE: dict[tuple[str, tuple[tuple[str, int, int], ...]], list["DatasetInfo"]] = {}

# Column names checked in order when the caller does not choose an outcome.
# Classification targets must be discrete; regression targets are numeric.
CLASSIFICATION_TARGETS = (
    "target", "label", "class", "outcome", "is_fraud", "is_fraudulent",
    "fraud", "deposit", "loan_status", "loan_approved", "default",
    "is_default", "churn", "attrition", "converted", "purchased",
    "survived", "is_fatal", "severity", "sentiment", "exited", "travel_insurance",
)
REGRESSION_TARGETS = (
    "price", "salary", "cost", "charges", "sales", "revenue", "close",
    "value", "financial_distress",
)

TIMESTAMP_TOKENS = {"date", "datetime", "timestamp", "period"}
ENTITY_TOKENS = {
    "id", "user", "user_id", "customer", "customer_id", "account",
    "account_id", "company", "company_id", "employee", "employee_id",
    "patient", "patient_id", "transaction_id", "card_id", "client",
}
ID_TOKENS = {"id", "index", "unnamed_0"}


class DatasetError(ValueError):
    """A dataset cannot be listed or sampled."""


class DatasetNotFound(DatasetError):
    """The requested dataset is not part of the discovered catalog."""


@dataclass(frozen=True)
class DatasetInfo:
    id: str
    file: str
    format: str
    supported: bool
    reason: str | None
    size_bytes: int
    rows: int
    columns: list[str]

    def payload(self) -> dict[str, Any]:
        return asdict(self)


def catalog_dir() -> Path:
    configured = get_settings().datasets_dir
    if configured is not None:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parent / "datasets"


def _normalize(name: str) -> str:
    return normalize(name)


def _rows_in_csv(path: Path) -> int:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return max(0, sum(1 for _ in csv.reader(handle)) - 1)
    except (OSError, UnicodeError, csv.Error):
        return 0


def _columns_in_csv(path: Path) -> list[str]:
    try:
        frame = pd.read_csv(path, nrows=0)
        return [str(column) for column in frame.columns]
    except (OSError, ValueError, pd.errors.ParserError):
        return []


def _json_table(path: Path) -> pd.DataFrame:
    """Read a bounded flat record array; never execute or silently flatten input."""
    if path.stat().st_size > MAX_JSON_BYTES:
        raise DatasetError("JSON datasets must be at most 8 MiB.")
    def reject_constant(value):
        raise DatasetError(f"Non-finite JSON number: {value}")
    with path.open(encoding="utf-8-sig") as handle:
        rows = json.load(handle, parse_constant=reject_constant)
    if not isinstance(rows, list) or not rows:
        raise DatasetError("JSON datasets need a non-empty array of records.")
    if len(rows) > 100_000:
        raise DatasetError("JSON datasets are limited to 100,000 records.")
    for row in rows:
        if not isinstance(row, dict) or not row:
            raise DatasetError("Every JSON row must be a non-empty object.")
        for key, value in row.items():
            if not str(key).strip() or isinstance(value, (dict, list)):
                raise DatasetError("JSON datasets need named columns containing scalar values.")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isfinite(value):
                raise DatasetError("JSON dataset numbers must be finite.")
    return pd.DataFrame(rows)


def discover(root: Path | None = None) -> list[DatasetInfo]:
    """List datasets from the configured directory; missing directories are empty."""
    root = Path(root) if root is not None else catalog_dir()
    if not root.is_dir():
        return []
    entries = sorted(
        (path for path in root.iterdir()
         if path.is_file() and not path.is_symlink() and path.suffix.lower() in LISTED_SUFFIXES),
        key=lambda item: item.name.lower(),
    )
    signature = tuple((path.name, path.stat().st_size, path.stat().st_mtime_ns)
                      for path in entries)
    key = (str(root.resolve()), signature)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    found: list[DatasetInfo] = []
    reserved_ids = {path.stem for path in entries}
    used_ids = set()
    for path in entries:
        suffix = path.suffix.lower()
        supported = suffix in SUPPORTED_SUFFIXES
        if suffix == ".json":
            try:
                frame = _json_table(path)
                columns, rows, reason = list(frame.columns), len(frame), None
            except (OSError, ValueError, UnicodeError) as error:
                columns, rows, reason, supported = [], 0, str(error), False
        elif supported:
            columns = _columns_in_csv(path)
            rows = _rows_in_csv(path)
            reason = None if columns else "The file has no readable header row."
            supported = bool(columns)
        else:
            columns = []
            rows = 0
            reason = "Parquet is not readable in this runtime: no parquet engine is installed."
        dataset_id = path.stem
        if dataset_id in used_ids:
            candidate = f"{path.stem}__{suffix.lstrip('.')}"
            dataset_id = candidate
            counter = 2
            while dataset_id in used_ids or dataset_id in reserved_ids:
                dataset_id = f"{candidate}_{counter}"
                counter += 1
        used_ids.add(dataset_id)
        found.append(DatasetInfo(
            id=dataset_id,
            file=path.name,
            format=suffix.lstrip("."),
            supported=supported,
            reason=reason,
            size_bytes=path.stat().st_size,
            rows=rows,
            columns=columns,
        ))
    _CACHE.clear()
    _CACHE[key] = found
    return found


def _entry(dataset_id: str, root: Path | None = None) -> DatasetInfo:
    for item in discover(root):
        if item.id == dataset_id:
            return item
    raise DatasetNotFound(f"Unknown dataset: {dataset_id}")


def _clean_text(value: Any) -> str | None:
    text = str(value).strip()
    if not text:
        return None
    return text


def _scalar(value: Any) -> Any:
    """Convert a pandas cell into a finite scalar JSON value, or omit it."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (datetime, pd.Timestamp, np.datetime64)):
        return pd.Timestamp(value).isoformat().replace("+00:00", "Z")
    return _clean_text(value)


def _is_numeric(series: pd.Series) -> bool:
    return is_numeric(series)


def _parse_times(series: pd.Series) -> pd.Series:
    text = series.astype('string').str.strip().str.replace(r'\.0$', '', regex=True)
    quarters = text.str.fullmatch(r'\d{4}-?Q[1-4]', na=False)
    if quarters.mean() >= .8:
        result = pd.Series(pd.NaT, index=series.index, dtype='datetime64[ns, UTC]')
        result.loc[quarters] = pd.PeriodIndex(text.loc[quarters].str.replace('-', '', regex=False), freq='Q').to_timestamp().tz_localize('UTC')
        return result
    if text.dropna().str.fullmatch(r'\d{8}').all():
        return pd.to_datetime(text, format='%Y%m%d', errors='coerce', utc=True)
    if pd.api.types.is_numeric_dtype(series):
        values = pd.to_numeric(series, errors='coerce')
        for unit in ('s', 'ms', 'us', 'ns'):
            parsed = pd.to_datetime(values, unit=unit, errors='coerce', utc=True)
            good = parsed.dt.year.between(1990, 2100)
            if good.mean() >= .8:
                return parsed.where(good)
        return pd.Series(pd.NaT, index=series.index, dtype='datetime64[ns, UTC]')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        return pd.to_datetime(text, errors='coerce', utc=True, format='mixed')


def _looks_like_dates(series: pd.Series) -> bool:
    text = series.astype("string").str.strip().replace("", pd.NA).dropna()
    if text.empty:
        return False
    sample = text.head(50)
    pattern = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}|^\d{1,2}[./]\d{1,2}[./]\d{2,4}")
    return float(sample.str.match(pattern).mean()) >= 0.8


def _timestamp_column(frame: pd.DataFrame) -> str | None:
    for column in frame.columns:
        tokens = set(_normalize(column).split("_"))
        hinted = bool(tokens & TIMESTAMP_TOKENS)
        series = frame[column]
        if pd.api.types.is_numeric_dtype(series):
            if not hinted:
                continue
            digits = series.dropna().astype(str).str.replace(r"\D", "", regex=True).str.len()
            if digits.empty or float(digits.min()) < 8:
                continue
        elif not hinted and not _looks_like_dates(series):
            # Do not parse free text (merchant categories, descriptions) as
            # dates just to discover that it is not one.
            continue
        parsed = _parse_times(series)
        ratio = float(parsed.notna().mean()) if len(series) else 0.0
        if ratio < 0.8:
            continue
        years = parsed.dropna().dt.year
        if not years.empty and (years.min() < 1900 or years.max() > 2100):
            continue
        if hinted or ratio >= 0.95:
            return column
    return None


def _entity_column(frame: pd.DataFrame, timestamp: str | None) -> str | None:
    for column in frame.columns:
        if column == timestamp:
            continue
        if _normalize(column) in ENTITY_TOKENS and frame[column].nunique(dropna=True) >= 2:
            return column
    return None


def resolve_target(frame: pd.DataFrame, requested: str | None) -> str | None:
    """Match a requested outcome to a real column, ignoring padding and case.

    A table may carry ``'  Sales '`` as a header. The sampled request stores the
    resolved name, so every later lookup must resolve it the same way instead of
    failing on the literal string the first pass produced.
    """
    if requested is None or requested in frame.columns:
        return requested
    wanted = _normalize(requested)
    matches = [column for column in frame.columns if _normalize(column) == wanted]
    return matches[0] if len(matches) == 1 else None


def detect_target(frame: pd.DataFrame, requested: str | None = None) -> str | None:
    """Pick a plausible outcome column; an explicit request always wins."""
    if requested:
        resolved = resolve_target(frame, requested)
        if resolved is None:
            raise DatasetError(f"Unknown outcome column: {requested}")
        return resolved
    by_name = {_normalize(column): column for column in frame.columns}
    for name in CLASSIFICATION_TARGETS:
        column = by_name.get(name)
        if column is None:
            continue
        distinct = frame[column].nunique(dropna=True)
        if 2 <= distinct <= MAX_TARGET_CLASSES:
            return column
    for name in REGRESSION_TARGETS:
        column = by_name.get(name)
        if column is None or not _is_numeric(frame[column]):
            continue
        if frame[column].nunique(dropna=True) >= 2:
            return column
    # Anything else would be a guess. Naming a driver column as the outcome
    # would report a confident association with something that is not an
    # outcome, so the caller is asked to choose explicitly instead.
    return None


def _sample(frame: pd.DataFrame, limit: int, target: str | None = None,
            requested_kind: str | None = None) -> pd.DataFrame:
    limit = max(1, min(int(limit), MAX_LIMIT, len(frame)))
    if limit >= len(frame):
        return frame
    # Content hashes make the choice stable under mere CSV row reordering.
    hashes = pd.util.hash_pandas_object(frame, index=False)
    ordered = frame.iloc[np.argsort(hashes.to_numpy(), kind='stable')]
    if target and (requested_kind or target_kind(frame[target], target)) == 'categorical':
        labels = ordered[target].astype('string').fillna('<missing>')
        groups = [(str(key), group) for key, group in ordered.groupby(labels, sort=True)]
        # Only stratify when the classes can share the budget; a table with more
        # classes than rows is not a classification outcome worth balancing.
        if 1 <= len(groups) <= min(limit // MIN_SAMPLED_CLASS, MAX_TARGET_CLASSES):
            quotas = [max(1, int(len(group) * limit / len(frame))) for _, group in groups]
            # Give every retained class a usable floor, taking rows from the
            # classes that can spare them most.
            floor = min(MIN_SAMPLED_CLASS, min(len(group) for _, group in groups))
            while sum(quotas) > limit:
                donors = [i for i, q in enumerate(quotas) if q > floor]
                if not donors:
                    # The floor itself does not fit: fall back to proportion.
                    quotas = [max(1, int(len(group) * limit / len(frame))) for _, group in groups]
                    while sum(quotas) > limit:
                        top = max((i for i, q in enumerate(quotas) if q > 1),
                                  key=lambda i: quotas[i], default=None)
                        if top is None:
                            break
                        quotas[top] -= 1
                    break
                quotas[max(donors, key=lambda i: quotas[i])] -= 1
            for index, (_, group) in enumerate(groups):
                while quotas[index] < floor:
                    donors = [i for i, q in enumerate(quotas) if q > floor]
                    if not donors:
                        break
                    quotas[max(donors, key=lambda i: quotas[i])] -= 1
                    quotas[index] += 1
            while sum(quotas) < limit:
                index = max((i for i, (_, g) in enumerate(groups) if quotas[i] < len(g)),
                            key=lambda i: len(groups[i][1]) * limit / len(frame) - quotas[i])
                quotas[index] += 1
            chosen = pd.concat([group.iloc[:quota] for (_, group), quota in zip(groups, quotas)])
            return chosen.sort_index()
    return ordered.iloc[:limit].sort_index()


def _records(frame: pd.DataFrame, timestamp_column: str | None,
             entity_column: str | None) -> list[dict[str, Any]]:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    parsed_times: list[datetime] | None = None
    if timestamp_column is not None:
        parsed = _parse_times(frame[timestamp_column])
        parsed_times = [value.to_pydatetime() for value in parsed]

    records: list[dict[str, Any]] = []
    for position, (_, row) in enumerate(frame.iterrows()):
        values: dict[str, Any] = {}
        for column in frame.columns:
            if column == timestamp_column:
                continue
            # iterrows can cast a mixed integer/float row to float, corrupting
            # large integer IDs. Read each column's own scalar dtype instead.
            cleaned = _scalar(frame[column].iloc[position])
            if cleaned is not None:
                values[str(column)] = cleaned
        record: dict[str, Any] = {
            "id": f"S-{position + 1:04d}",
            "timestamp": (parsed_times[position] if parsed_times and pd.notna(parsed_times[position])
                          else base + timedelta(seconds=position)).isoformat().replace("+00:00", "Z"),
        }
        if entity_column is not None:
            entity = _scalar(frame[entity_column].iloc[position])
            if isinstance(entity, (str, int, float)):
                record["entityId"] = str(entity)
        record.update(values)
        records.append(record)
    return records


def _build(dataset_id: str, frame: pd.DataFrame, total_rows: int, limit: int,
           target: str | None, requested_kind: str | None = None) -> dict[str, Any]:
    resolved_target = detect_target(frame, target)
    sample = _sample(frame, limit, resolved_target, requested_kind)
    timestamp_column = _timestamp_column(sample)
    entity_column = _entity_column(sample, timestamp_column)
    records = _records(sample, timestamp_column, entity_column)
    timestamp_note = timestamp_column or "synthetic"
    invalid_times = int(_parse_times(sample[timestamp_column]).isna().sum()) if timestamp_column else 0
    kind = (requested_kind or target_kind(frame[resolved_target], resolved_target)) if resolved_target else 'none'
    distribution = (frame[resolved_target].value_counts(dropna=False).to_dict()
                    if resolved_target and kind == 'categorical' else {})
    smallest_class = min(distribution.values()) if distribution else 0
    description = encode_dataset_metadata(dataset_id, {
        'rows': f'{len(records)}/{total_rows}', 'target': resolved_target or 'none',
        'timestamp': timestamp_note, 'target_kind': kind, 'sampling': 'content_hash_stratified',
        'invalid_timestamps': invalid_times, 'population_classes': len(distribution),
        'population_min_class': smallest_class,
    })
    symptoms = [
        f"{len(records)} of {total_rows} rows sampled for tabular profiling.",
        (f"Outcome column: {resolved_target}." if resolved_target
         else "No outcome column was detected; the profile reports measured anomalies."),
    ]
    return {
        "data": {
            "title": f"Dataset review: {dataset_id}",
            "symptoms": symptoms,
            "sources": [{
                "id": "dataset",
                "name": dataset_id,
                "description": description,
                "records": records,
            }],
        }
    }


def build_request(dataset_id: str, limit: int = DEFAULT_LIMIT,
                  target: str | None = None, incident_id: str | None = None,
                  root: Path | None = None, max_body_bytes: int | None = None,
                  requested_kind: str | None = None) -> dict[str, Any]:
    """Sample a dataset into the shared analysis request contract."""
    root = Path(root) if root is not None else catalog_dir()
    entry = _entry(dataset_id, root)
    if not entry.supported:
        raise DatasetError(entry.reason or f"{entry.file} is not supported")
    path = root / entry.file
    if path.is_symlink() or path.parent.resolve() != root.resolve() or not path.resolve().is_relative_to(root.resolve()):
        raise DatasetError("Dataset path escapes the catalog directory")
    try:
        frame = _json_table(path) if entry.format == "json" else pd.read_csv(path, low_memory=False)
    except (OSError, ValueError, pd.errors.ParserError) as error:
        raise DatasetError(f"Could not read {entry.file}: {error}") from error
    if frame.empty:
        raise DatasetError(f"{entry.file} has no data rows")
    if target is not None:
        requested = target
        target = resolve_target(frame, target)
        if target is None:
            raise DatasetError(f"Unknown outcome column: {requested}")
    if requested_kind not in {None, 'numeric', 'categorical'}:
        raise DatasetError('Outcome type must be numeric or categorical')
    selected = detect_target(frame, target)
    if requested_kind and not selected:
        raise DatasetError('Choose an outcome column before selecting its type')
    if requested_kind == 'numeric' and not _is_numeric(frame[selected]):
        raise DatasetError('The selected numeric outcome cannot be parsed as numbers')

    # Never overwrite contract fields with same-named input columns. Preserve
    # their values under an unambiguous name and remap explicit targets too.
    for column in list(frame.columns):
        if column in {'id', 'timestamp', 'entityId', 'entity_id'}:
            renamed = f'column__{column}'
            while renamed in frame.columns:
                renamed = 'column__' + renamed
            frame = frame.rename(columns={column: renamed})
            if target == column:
                target = renamed
    # Parse only columns with a high conversion rate; missing/invalid values
    # stay missing. Raw CSVs are never rewritten.
    date_column = _timestamp_column(frame)
    for column in frame.columns:
        identifier = (_normalize(column) in ID_TOKENS | ENTITY_TOKENS
                      or _normalize(column).endswith('_id') or column.startswith('column__'))
        if column != date_column and not identifier and _is_numeric(frame[column]):
            frame[column] = numeric_values(frame[column])

    current = max(1, min(int(limit), MAX_LIMIT, len(frame)))
    payload: dict[str, Any] | None = None
    body_limit = min(MAX_ENVELOPE_BYTES, max_body_bytes or get_settings().max_body_bytes)
    while True:
        payload = _build(dataset_id, frame, len(frame), current, target, requested_kind)
        if incident_id:
            payload['data']['incidentId'] = incident_id
        normalized = AnalysisRequest.model_validate(payload).model_dump(mode='json', by_alias=True, exclude_none=True)
        byte_count = len(json.dumps(normalized, ensure_ascii=False, allow_nan=False).encode('utf-8'))
        if byte_count <= body_limit:
            break
        if current <= 1:
            raise DatasetError("The sampled dataset is too large for the request body limit")
        current = max(1, int(current * 0.7))
    return normalized
