from typing import Literal
from pydantic import Field
from .base import ContractModel, NonBlank


class ImportRequest(ContractModel):
    format: Literal["json", "csv"]
    content: NonBlank
    incident_id: NonBlank | None = None


class DatasetSelection(ContractModel):
    """A bounded request to sample one catalog dataset."""
    dataset: NonBlank
    limit: int = Field(default=300, ge=1, le=1000)
    target: NonBlank | None = None
    target_kind: Literal['numeric', 'categorical'] | None = None
    incident_id: NonBlank | None = None
