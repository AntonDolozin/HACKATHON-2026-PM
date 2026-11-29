package com.hackathon.app.analytics;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.model.DatasetRequest;
import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.server.RequestIds;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.StatisticsResult;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;
import java.nio.charset.StandardCharsets;

@Component
public class HttpAnalyticsGateway implements AnalyticsGateway {
    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;
    private final int maxBodyBytes;

    public HttpAnalyticsGateway(RestTemplate analyticsRestTemplate, ObjectMapper objectMapper,
                                @Value("${analytics.max-body-bytes}") int maxBodyBytes) {
        this.restTemplate = analyticsRestTemplate;
        this.objectMapper = objectMapper;
        if (maxBodyBytes < 1) throw new IllegalArgumentException("analytics.max-body-bytes must be positive");
        this.maxBodyBytes = maxBodyBytes;
    }

    @Override
    public AnalysisRequest importData(ImportRequest request) {
        return post("/v1/imports", request, AnalysisRequest.class);
    }

    @Override
    public StatisticsResult statistics(AnalysisRequest request) {
        return post("/v1/statistics", request, StatisticsResult.class);
    }

    @Override
    public DiagnosisResult predict(AnalysisRequest request) {
        return post("/v1/predictions", request, DiagnosisResult.class);
    }

    @Override
    public JsonNode datasets() {
        HttpHeaders headers = new HttpHeaders();
        headers.set(RequestIds.HEADER, RequestIds.current());
        return restTemplate.exchange("/v1/datasets", HttpMethod.GET,
                new HttpEntity<>(headers), JsonNode.class).getBody();
    }

    @Override
    public AnalysisRequest datasetRequest(DatasetRequest request) {
        return post("/v1/datasets/request", request, AnalysisRequest.class);
    }

    private <T> T post(String path, Object request, Class<T> responseType) {
        byte[] body = objectMapper.valueToTree(request).toString().getBytes(StandardCharsets.UTF_8);
        if (body.length > maxBodyBytes) throw new PayloadTooLargeException();
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set(RequestIds.HEADER, RequestIds.current());
        // The minimal WSGI server requires a fixed-length request body.
        headers.setContentLength(body.length);
        return restTemplate.postForObject(path, new HttpEntity<>(body, headers), responseType);
    }
}
