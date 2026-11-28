package com.hackathon.app.analytics;

import java.util.Map;
import java.util.Objects;

/** Temporary transport envelope; domain-specific schemas will be defined later. */
public record AnalysisRequest(Map<String, Object> data) {
    public AnalysisRequest {
        Objects.requireNonNull(data, "data is required");
    }
}
