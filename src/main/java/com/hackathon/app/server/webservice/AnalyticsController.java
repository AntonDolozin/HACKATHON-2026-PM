package com.hackathon.app.server.webservice;

import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.analytics.model.DiagnosisResult;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.analytics.AnalyticsGateway;

@RestController
@RequestMapping("/api")
public class AnalyticsController {
    private final AnalyticsGateway analytics;

    public AnalyticsController(AnalyticsGateway analytics) {
        this.analytics = analytics;
    }

    @PostMapping("/imports")
    public AnalysisRequest importData(@RequestBody ImportRequest request) {
        return analytics.importData(request);
    }

    @PostMapping("/statistics")
    public StatisticsResult statistics(@RequestBody AnalysisRequest request) {
        return analytics.statistics(request);
    }

    @PostMapping("/predictions")
    public DiagnosisResult predict(@RequestBody AnalysisRequest request) {
        return analytics.predict(request);
    }
}
