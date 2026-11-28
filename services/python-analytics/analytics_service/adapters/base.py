from typing import Protocol
from ..models import AnalysisRequest


class ImportFailure(ValueError):
    def __init__(self, message: str, details=None):
        super().__init__(message)
        self.details = details or []


class SourceAdapter(Protocol):
    def normalize(self, content: str, incident_id: str | None, max_rows: int) -> AnalysisRequest:
        ...


def attach_incident(request: AnalysisRequest, incident_id: str | None) -> AnalysisRequest:
    if incident_id is None:
        return request
    if request.data.incident_id not in (None, incident_id):
        raise ImportFailure("Incident identifiers do not match.",
                            [{"field": "incidentId", "message": "Must match data.incidentId in the imported JSON."}])
    return request.model_copy(update={"data": request.data.model_copy(update={"incident_id": incident_id})})
