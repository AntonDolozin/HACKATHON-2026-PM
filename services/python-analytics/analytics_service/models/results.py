from typing import Literal

from pydantic import AwareDatetime, Field

from .base import ContractModel, NonBlank


class Observation(ContractModel):
    id: NonBlank
    description: NonBlank
    evidence_ids: list[NonBlank] = Field(default_factory=list)


class DataQuality(ContractModel):
    input_count: int = Field(ge=0)
    missing_fields: list[NonBlank] = Field(default_factory=list)
    duplicate_ids: list[NonBlank] = Field(default_factory=list)


class TimelineEntry(ContractModel):
    timestamp: AwareDatetime
    description: NonBlank
    evidence_ids: list[NonBlank] = Field(default_factory=list)


class StatisticsResult(ContractModel):
    incident_id: NonBlank | None = None
    observations: list[Observation] = Field(default_factory=list)
    data_quality: DataQuality
    timeline: list[TimelineEntry] = Field(default_factory=list)


class Hypothesis(ContractModel):
    id: NonBlank
    title: NonBlank
    supporting_evidence_ids: list[NonBlank] = Field(default_factory=list)
    contradicting_evidence_ids: list[NonBlank] = Field(default_factory=list)
    missing_information: list[NonBlank] = Field(default_factory=list)


class DiagnosisResult(ContractModel):
    incident_id: NonBlank | None = None
    status: Literal["completed", "insufficient_data"]
    root_cause: NonBlank | None = None
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    explanation: NonBlank
