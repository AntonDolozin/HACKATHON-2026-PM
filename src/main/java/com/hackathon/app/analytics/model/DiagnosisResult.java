package com.hackathon.app.analytics.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

/** Result contract only; hypothesis comparison is not implemented. */
public record DiagnosisResult(String incidentId, Status status, String rootCause,
                              List<Hypothesis> hypotheses, String explanation) {
    public enum Status {
        @JsonProperty("completed") COMPLETED,
        @JsonProperty("insufficient_data") INSUFFICIENT_DATA
    }
    public record Hypothesis(String id, String title, List<String> supportingEvidenceIds,
                             List<String> contradictingEvidenceIds, List<String> missingInformation) {}
}
