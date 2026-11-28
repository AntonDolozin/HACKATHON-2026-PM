from ..models.ingestion import ImportRequest
from ..models import AnalysisRequest
from .base import SourceAdapter
from .csv_adapter import CsvAdapter
from .json_adapter import JsonAdapter

ADAPTERS: dict[str, SourceAdapter] = {"json": JsonAdapter(), "csv": CsvAdapter()}


def normalize_import(request: ImportRequest, max_rows: int = 1000) -> AnalysisRequest:
    return ADAPTERS[request.format].normalize(request.content, request.incident_id, max_rows)
