from typing import Literal
from .base import ContractModel, NonBlank


class ImportRequest(ContractModel):
    format: Literal["json", "csv"]
    content: NonBlank
    incident_id: NonBlank | None = None
