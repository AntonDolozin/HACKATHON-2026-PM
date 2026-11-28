package com.hackathon.app.server.webservice;

import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.service.IncidentService;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * {@code {"data":{"incidentId":"INC-001"}}} analyses the evidence stored in Redis;
 * a request with inline symptoms or evidence is forwarded to Python unchanged.
 */
@RestController
@RequestMapping("/api")
public class AnalyticsController {
    private final IncidentService incidents;

    public AnalyticsController(IncidentService incidents) {
        this.incidents = incidents;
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
