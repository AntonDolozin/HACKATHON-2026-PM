package com.hackathon.app.analytics;

import com.fasterxml.jackson.databind.JsonNode;
import com.hackathon.app.analytics.model.DatasetRequest;
import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.StatisticsResult;

public interface AnalyticsGateway {
    AnalysisRequest importData(ImportRequest request);
    StatisticsResult statistics(AnalysisRequest request);
    DiagnosisResult predict(AnalysisRequest request);
    JsonNode datasets();
    AnalysisRequest datasetRequest(DatasetRequest request);
}
