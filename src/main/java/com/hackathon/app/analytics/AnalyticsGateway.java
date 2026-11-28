package com.hackathon.app.analytics;

import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.StatisticsResult;

public interface AnalyticsGateway {
    AnalysisRequest importData(ImportRequest request);
    StatisticsResult statistics(AnalysisRequest request);
    DiagnosisResult predict(AnalysisRequest request);
}
