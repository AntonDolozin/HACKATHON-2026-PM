package com.hackathon.app.analytics;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;

import java.nio.charset.StandardCharsets;

@Component
public class HttpAnalyticsGateway implements AnalyticsGateway {
    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;

    public HttpAnalyticsGateway(RestTemplate analyticsRestTemplate, ObjectMapper objectMapper) {
        this.restTemplate = analyticsRestTemplate;
        this.objectMapper = objectMapper;
    }

    @Override
    public JsonNode statistics(AnalysisRequest request) {
        return post("/v1/statistics", request);
    }

    @Override
    public JsonNode predict(AnalysisRequest request) {
        return post("/v1/predictions", request);
    }

    private JsonNode post(String path, AnalysisRequest request) {
        byte[] body = objectMapper.valueToTree(request).toString().getBytes(StandardCharsets.UTF_8);
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        // The minimal WSGI server requires a fixed-length request body.
        headers.setContentLength(body.length);
        return restTemplate.postForObject(path, new HttpEntity<>(body, headers), JsonNode.class);
    }
}
