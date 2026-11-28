from pydantic import AwareDatetime, Field, model_validator

from .base import ContractModel, NonBlank


class Evidence(ContractModel):
    id: NonBlank
    source: NonBlank
    timestamp: AwareDatetime
    component: NonBlank | None = None
    observation: NonBlank


class AnalysisData(ContractModel):
    # Optional while the application is a skeleton; {} still reaches the 501 stub.
    incident_id: NonBlank | None = None
    symptoms: list[NonBlank] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_evidence_ids(self):
        ids = [item.id for item in self.evidence]
        if len(ids) != len(set(ids)):
            raise ValueError("Evidence IDs must be unique within a request")
        return self


class AnalysisRequest(ContractModel):
    data: AnalysisData
