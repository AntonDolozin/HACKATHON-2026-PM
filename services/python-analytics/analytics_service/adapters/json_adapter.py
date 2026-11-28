from pydantic import ValidationError
from ..errors import validation_details
from ..models import AnalysisRequest
from .base import ImportFailure, attach_incident


class JsonAdapter:
    def normalize(self, content: str, incident_id: str | None, max_rows: int) -> AnalysisRequest:
        try:
            request = AnalysisRequest.model_validate_json(content)
        except ValidationError as error:
            raise ImportFailure("JSON does not match the evidence contract.", validation_details(error)) from error
        if len(request.data.evidence) + sum(len(source.records) for source in request.data.sources) > max_rows:
            raise ImportFailure("The import contains too many evidence records.")
        return attach_incident(request, incident_id)
