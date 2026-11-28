package com.hackathon.app.analytics;

import com.hackathon.app.analytics.model.AnalysisData;
import java.util.Objects;

public record AnalysisRequest(AnalysisData data) {
    public AnalysisRequest {
        Objects.requireNonNull(data, "data is required");
    }
}
