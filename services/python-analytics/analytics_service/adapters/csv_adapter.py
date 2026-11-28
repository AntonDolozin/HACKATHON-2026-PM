import csv
from io import StringIO
from pydantic import ValidationError
from ..errors import validation_details
from ..models import AnalysisRequest
from .base import ImportFailure

REQUIRED = {"id", "source", "timestamp", "observation"}
ALLOWED = REQUIRED | {"component"}


class CsvAdapter:
    def normalize(self, content: str, incident_id: str | None, max_rows: int) -> AnalysisRequest:
        reader = csv.DictReader(StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
        records = []
        try:
            headers = reader.fieldnames or []
            if len(headers) != len(set(headers)) or not REQUIRED.issubset(headers) or set(headers) - ALLOWED:
                raise ImportFailure("CSV must use the canonical evidence columns.",
                                    [{"field": "content.columns", "message": "Required: id, source, timestamp, observation. Optional: component."}])
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ImportFailure("CSV row has an incorrect number of columns.",
                                        [{"field": f"content.rows[{reader.line_num}]", "message": "Column count must match the header."}])
                if not any(value.strip() for value in row.values()):
                    continue
                if len(records) >= max_rows:
                    raise ImportFailure("The import contains too many evidence records.")
                if not row.get("component"):
                    row.pop("component", None)
                records.append(row)
        except csv.Error as error:
            raise ImportFailure("Malformed CSV.") from error
        try:
            return AnalysisRequest.model_validate({"data": {"incidentId": incident_id, "evidence": records}})
        except ValidationError as error:
            raise ImportFailure("CSV contains invalid evidence.", validation_details(error)) from error
