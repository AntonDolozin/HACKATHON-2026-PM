"""Catalog and adapter for the local tabular datasets.

The incident contract is evidence-first: analysts send sources, records and
observations. Business datasets are ordinary CSV tables with arbitrary
schemas, so this module turns a bounded, deterministic sample of a table into
the same contract instead of pretending every file already has canonical
evidence columns.

Guarantees:

* only files discovered in the configured directory can be read (no path
  traversal, no arbitrary paths from the browser);
* the sample is deterministic (evenly spaced rows, no randomness);
* every emitted record keeps its original column values as scalar JSON;
* a timestamp is derived only when the table has no usable date column, and
  that derivation is recorded in the source description;
* the serialized request stays under the same body limit as the HTTP API.

Parquet is listed when present but reported as unsupported: the runtime image
does not install a parquet engine.
"""
from __future__ import annotations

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

DEFAULT_LIMIT = 300
MAX_LIMIT = 1000
MAX_ENVELOPE_BYTES = 900_000
MAX_TEXT_CHARS = 200
MAX_TARGET_CLASSES = 50

SUPPORTED_SUFFIXES = {".csv": "csv"}
LISTED_SUFFIXES = {".csv": "csv", ".parquet": "parquet"}
_CACHE: dict[tuple[str, tuple[tuple[str, int, int], ...]], list["DatasetInfo"]] = {}

# Column names checked in order when the caller does not choose an outcome.
# Classification targets must be discrete; regression targets are numeric.
CLASSIFICATION_TARGETS = (
    "target", "label", "class", "outcome", "is_fraud", "is_fraudulent",
    "fraud", "deposit", "loan_status", "loan_approved", "default",
    "is_default", "churn", "attrition", "converted", "purchased",
    "survived", "financial_distress", "is_fatal", "severity", "sentiment",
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
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def _rows_in_csv(path: Path) -> int:
    try:
        with path.open("rb") as handle:
            return max(0, sum(1 for _ in handle) - 1)
    except OSError:
        return 0


def _columns_in_csv(path: Path) -> list[str]:
    try:
        frame = pd.read_csv(path, nrows=0)
        return [str(column) for column in frame.columns]
    except (OSError, ValueError, pd.errors.ParserError):
        return []


def discover(root: Path | None = None) -> list[DatasetInfo]:
    """List datasets from the configured directory; missing directories are empty."""
    root = Path(root) if root is not None else catalog_dir()
    if not root.is_dir():
        return []
    entries = sorted(
        (path for path in root.iterdir()
         if path.is_file() and path.suffix.lower() in LISTED_SUFFIXES),
        key=lambda item: item.name.lower(),
    )
    signature = tuple((path.name, path.stat().st_size, path.stat().st_mtime_ns)
                      for path in entries)
    key = (str(root.resolve()), signature)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    found: list[DatasetInfo] = []
    for path in entries:
        suffix = path.suffix.lower()
        supported = suffix in SUPPORTED_SUFFIXES
        if supported:
            columns = _columns_in_csv(path)
            rows = _rows_in_csv(path)
            reason = None if columns else "The file has no readable header row."
            supported = bool(columns)
        else:
            columns = []
            rows = 0
            reason = "Parquet is not readable in this runtime: no parquet engine is installed."
        found.append(DatasetInfo(
            id=path.stem,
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
    return text[:MAX_TEXT_CHARS]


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
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    text = series.astype("string").str.strip().replace("", pd.NA).dropna()
    if text.empty:
        return False
    return float(pd.to_numeric(text, errors="coerce").notna().mean()) >= 0.9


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
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            parsed = pd.to_datetime(series, errors="coerce", utc=True)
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


def detect_target(frame: pd.DataFrame, requested: str | None = None) -> str | None:
    """Pick a plausible outcome column; an explicit request always wins."""
    if requested:
        if requested not in frame.columns:
            raise DatasetError(f"Unknown outcome column: {requested}")
        return requested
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
        if frame[column].nunique(dropna=True) > MAX_TARGET_CLASSES:
            return column
    return None


def _sample(frame: pd.DataFrame, limit: int) -> pd.DataFrame:
    limit = max(1, min(int(limit), MAX_LIMIT, len(frame)))
    if limit >= len(frame):
        return frame
    positions = np.linspace(0, len(frame) - 1, limit).round().astype(int)
    return frame.iloc[sorted(set(int(position) for position in positions))]


def _records(frame: pd.DataFrame, timestamp_column: str | None,
             entity_column: str | None) -> list[dict[str, Any]]:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    parsed_times: list[datetime] | None = None
    if timestamp_column is not None:
        parsed = pd.to_datetime(frame[timestamp_column], errors="coerce", utc=True)
        parsed_times = [value.to_pydatetime() for value in parsed]

    records: list[dict[str, Any]] = []
    for position, (_, row) in enumerate(frame.iterrows()):
        values: dict[str, Any] = {}
        for column in frame.columns:
            if column == timestamp_column:
                continue
            cleaned = _scalar(row[column])
            if cleaned is not None:
                values[str(column)] = cleaned
        record: dict[str, Any] = {
            "id": f"S-{position + 1:04d}",
            "timestamp": (parsed_times[position] if parsed_times and pd.notna(parsed_times[position])
                          else base + timedelta(seconds=position)).isoformat().replace("+00:00", "Z"),
        }
        if entity_column is not None:
            entity = _scalar(row[entity_column])
            if isinstance(entity, (str, int)):
                record["entityId"] = str(entity)
        record.update(values)
        records.append(record)
    return records


def _build(dataset_id: str, frame: pd.DataFrame, total_rows: int, limit: int,
           target: str | None) -> dict[str, Any]:
    sample = _sample(frame, limit)
    timestamp_column = _timestamp_column(sample)
    entity_column = _entity_column(sample, timestamp_column)
    resolved_target = detect_target(sample, target)
    records = _records(sample, timestamp_column, entity_column)
    timestamp_note = timestamp_column or "synthetic"
    description = (f"dataset:{dataset_id};rows={len(records)}/{total_rows};"
                   f"target={resolved_target or 'none'};timestamp={timestamp_note}")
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
                  root: Path | None = None) -> dict[str, Any]:
    """Sample a dataset into the shared analysis request contract."""
    root = Path(root) if root is not None else catalog_dir()
    entry = _entry(dataset_id, root)
    if not entry.supported:
        raise DatasetError(entry.reason or f"{entry.file} is not supported")
    path = root / entry.file
    if path.parent.resolve() != root.resolve():
        raise DatasetError("Dataset path escapes the catalog directory")
    try:
        frame = pd.read_csv(path, low_memory=False)
    except (OSError, ValueError, pd.errors.ParserError) as error:
        raise DatasetError(f"Could not read {entry.file}: {error}") from error
    if frame.empty:
        raise DatasetError(f"{entry.file} has no data rows")
    if target is not None and target not in frame.columns:
        raise DatasetError(f"Unknown outcome column: {target}")

    current = max(1, min(int(limit), MAX_LIMIT, len(frame)))
    payload: dict[str, Any] | None = None
    for _ in range(8):
        payload = _build(dataset_id, frame, len(frame), current, target)
        if len(AnalysisRequest.model_validate(payload).model_dump_json(by_alias=True)) <= MAX_ENVELOPE_BYTES:
            break
        if current <= 50:
            raise DatasetError("The sampled dataset is too large for the request body limit")
        current = max(50, int(current * 0.7))
    assert payload is not None
    if incident_id:
        payload["data"]["incidentId"] = incident_id
    return AnalysisRequest.model_validate(payload).model_dump(mode="json", by_alias=True, exclude_none=True)
