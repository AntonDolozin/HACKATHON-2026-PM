from typing import Literal
import math
from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from .base import ContractModel, NonBlank


class Evidence(ContractModel):
    id: NonBlank
    source: NonBlank
    timestamp: AwareDatetime
    component: NonBlank | None = None
    observation: NonBlank


class InitialHypothesis(ContractModel):
    title: NonBlank
    description: NonBlank | None = None


class SourceRecord(ContractModel):
    # Source-specific columns are flat JSON values, never executable paths.
    model_config = ConfigDict(extra="allow")
    id: NonBlank
    timestamp: AwareDatetime
    entity_id: NonBlank | None = None

    @model_validator(mode="after")
    def flat_columns(self):
        if any(isinstance(value, (dict, list)) or (isinstance(value, float) and not math.isfinite(value))
               for value in (self.model_extra or {}).values()):
            raise ValueError("Source record columns must be scalar JSON values")
        return self


class Source(ContractModel):
    id: NonBlank
    name: NonBlank | None = None
    description: NonBlank | None = None
    records: list[SourceRecord]


class AnalysisData(ContractModel):
    # Keep the original envelope and allow legacy evidence-only requests.
    incident_id: NonBlank | None = None
    symptoms: list[NonBlank] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    title: NonBlank | None = None
    initial_hypothesis: InitialHypothesis | None = None
    sources: list[Source] = Field(default_factory=list)
    mock_case: Literal["hidden_cause", "initial_confirmed", "insufficient_data"] | None = None

    @model_validator(mode="after")
    def unique_evidence_ids(self):
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Source IDs must be unique")
        ids = [item.id for item in self.evidence] + [record.id for source in self.sources for record in source.records]
        if len(ids) != len(set(ids)):
            raise ValueError("Evidence IDs must be unique within a request")
        return self


class AnalysisRequest(ContractModel):
    data: AnalysisData
