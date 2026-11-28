package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.AnalyticsGateway;

@RestController
@RequestMapping("/api")
public class AnalyticsController {
    private final AnalyticsGateway analytics;

    public AnalyticsController(AnalyticsGateway analytics) {
        this.analytics = analytics;
    }

    @PostMapping("/statistics")
    public JsonNode statistics(@RequestBody AnalysisRequest request) {
        return analytics.statistics(request);
    }

    @PostMapping("/predictions")
    public JsonNode predict(@RequestBody AnalysisRequest request) {
        return analytics.predict(request);
    }
}
