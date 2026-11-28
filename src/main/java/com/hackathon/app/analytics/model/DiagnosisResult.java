package com.hackathon.app.analytics.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/** Hypothesis comparison computed by the Python service (live) or a labelled fixture (mock); {@code meta.mode} says which. */
public record DiagnosisResult(String contractVersion, String incidentId, Status status, String rootCause,
                              List<Hypothesis> hypotheses, String explanation,
                              String rootCauseHypothesisId, Double confidence, List<EvidenceStep> evidenceChain,
                              List<String> uncertainty, ResultMeta meta) {
    public enum Status {
        @JsonProperty("completed") COMPLETED,
        @JsonProperty("root_cause_found") ROOT_CAUSE_FOUND,
        @JsonProperty("initial_hypothesis_confirmed") INITIAL_HYPOTHESIS_CONFIRMED,
        @JsonProperty("insufficient_data") INSUFFICIENT_DATA
    }
    public record Hypothesis(String id, String title, boolean obvious, String verdict, Double score,
                             String rationale, String rejectionReason, List<String> supportingEvidenceIds,
                             List<String> contradictingEvidenceIds, List<String> missingInformation) {}
    public record EvidenceStep(int step, String statement, List<String> evidenceIds) {}
}
