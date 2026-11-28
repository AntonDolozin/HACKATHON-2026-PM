package com.hackathon.app.analytics;

import com.fasterxml.jackson.databind.JsonNode;

/** Boundary between the Java application and the separate Python service. */
public interface AnalyticsGateway {
    JsonNode statistics(AnalysisRequest request);
    JsonNode predict(AnalysisRequest request);
}
