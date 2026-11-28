from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .base import ContractModel, NonBlank


class Observation(ContractModel):
    id: NonBlank
    description: NonBlank | None = None
    kind: Literal["anomaly", "lag", "group_difference", "temporal_order", "data_quality"] | None = None
    statement: NonBlank | None = None
    metric: NonBlank | None = None
    value: float | None = Field(default=None, allow_inf_nan=False)
    baseline: float | None = Field(default=None, allow_inf_nan=False)
    strength: float | None = Field(default=None, ge=0, le=1)
    evidence_ids: list[NonBlank] = Field(default_factory=list)

    @model_validator(mode="after")
    def has_text(self):
        if not (self.description or self.statement):
            raise ValueError("An observation needs description or statement")
        return self


class QualityIssue(ContractModel):
    source_id: NonBlank
    severity: Literal["low", "medium", "high"]
    description: NonBlank


class DataQuality(ContractModel):
    input_count: int = Field(default=0, ge=0)
    missing_fields: list[NonBlank] = Field(default_factory=list)
    duplicate_ids: list[NonBlank] = Field(default_factory=list)
    issues: list[QualityIssue] = Field(default_factory=list)


class TimelineEntry(ContractModel):
    timestamp: AwareDatetime
    description: NonBlank | None = None
    source_id: NonBlank | None = None
    label: NonBlank | None = None
    evidence_ids: list[NonBlank] = Field(default_factory=list)


class TimeRange(ContractModel):
    from_: AwareDatetime | None = Field(default=None, alias="from")
    to: AwareDatetime | None = None


class SourceSummary(ContractModel):
    id: NonBlank
    record_count: int = Field(ge=0)
    time_range: TimeRange
    duplicate_count: int = Field(default=0, ge=0)
    missing_rate: float = Field(default=0, ge=0, le=1)


class ResultMeta(ContractModel):
    mode: Literal["mock", "live"]
    llm: NonBlank | None = None
    generated_at: AwareDatetime


class StatisticsResult(ContractModel):
    contract_version: Literal["0.1"] = "0.1"
    incident_id: NonBlank | None = None
    observations: list[Observation] = Field(default_factory=list)
    data_quality: DataQuality
    timeline: list[TimelineEntry] = Field(default_factory=list)
    sources: list[SourceSummary] = Field(default_factory=list)
    meta: ResultMeta | None = None


class Hypothesis(ContractModel):
    id: NonBlank
    title: NonBlank
    obvious: bool = False
    verdict: Literal["confirmed", "rejected", "open"] = "open"
    score: float | None = Field(default=None, ge=0, le=1)
    rationale: NonBlank | None = None
    rejection_reason: NonBlank | None = None
    supporting_evidence_ids: list[NonBlank] = Field(default_factory=list)
    contradicting_evidence_ids: list[NonBlank] = Field(default_factory=list)
    missing_information: list[NonBlank] = Field(default_factory=list)

    @model_validator(mode="after")
    def rejection_has_reason(self):
        if self.verdict == "rejected" and not self.rejection_reason:
            raise ValueError("Rejected hypotheses require rejectionReason")
        return self


class EvidenceStep(ContractModel):
    step: int = Field(ge=1)
    statement: NonBlank
    evidence_ids: list[NonBlank]


class DiagnosisResult(ContractModel):
    contract_version: Literal["0.1"] = "0.1"
    incident_id: NonBlank | None = None
    status: Literal["completed", "root_cause_found", "initial_hypothesis_confirmed", "insufficient_data"]
    root_cause: NonBlank | None = None
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    explanation: NonBlank
    root_cause_hypothesis_id: NonBlank | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence_chain: list[EvidenceStep] = Field(default_factory=list)
    uncertainty: list[NonBlank] = Field(default_factory=list)
    meta: ResultMeta | None = None

    @model_validator(mode="after")
    def valid_winner(self):
        ids = [hypothesis.id for hypothesis in self.hypotheses]
        if len(ids) != len(set(ids)):
            raise ValueError("Hypothesis IDs must be unique")
        if self.status == "insufficient_data":
            if self.root_cause_hypothesis_id is not None or self.confidence is not None or self.root_cause is not None:
                raise ValueError("Insufficient data cannot claim a root cause")
        elif self.status != "completed":
            winner = next((h for h in self.hypotheses if h.id == self.root_cause_hypothesis_id), None)
            if winner is None or winner.verdict != "confirmed" or self.confidence is None:
                raise ValueError("A diagnosis needs a confirmed winning hypothesis and confidence")
            if winner.obvious != (self.status == "initial_hypothesis_confirmed"):
                raise ValueError("Diagnosis status must agree with the winning hypothesis")
        return self
