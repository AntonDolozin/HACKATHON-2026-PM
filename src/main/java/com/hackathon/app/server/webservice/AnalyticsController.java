package com.hackathon.app.server.webservice;

import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.AnalyticsGateway;
import com.hackathon.app.analytics.model.DatasetRequest;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.service.IncidentService;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class AnalyticsController {
    private final IncidentService incidents;
    private final AnalyticsGateway analytics;

    public AnalyticsController(IncidentService incidents, AnalyticsGateway analytics) {
        this.incidents = incidents;
        this.analytics = analytics;
    }

    @PostMapping("/imports")
    public AnalysisRequest importData(@RequestBody ImportRequest request) {
        return analytics.importData(request);
    }

    @GetMapping("/datasets")
    public JsonNode datasets() {
        return analytics.datasets();
    }

    @PostMapping("/datasets/request")
    public AnalysisRequest dataset(@RequestBody DatasetRequest request) {
        return analytics.datasetRequest(request);
    }

    @PostMapping("/statistics")
    public StatisticsResult statistics(@RequestBody AnalysisRequest request) {
        return incidents.statistics(request);
    }

    @PostMapping("/predictions")
    public DiagnosisResult predict(@RequestBody AnalysisRequest request) {
        return incidents.predict(request);
    }
}
