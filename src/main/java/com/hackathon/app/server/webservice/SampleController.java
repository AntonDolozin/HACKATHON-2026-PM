package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.AnalysisRequest;
import org.springframework.core.io.ClassPathResource;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import java.io.IOException;

@RestController
public class SampleController {
    private final ObjectMapper mapper;
    public SampleController(ObjectMapper mapper) { this.mapper = mapper; }

    /** Synthetic input only; expected diagnoses remain outside the browser request. */
    @GetMapping("/api/samples/vip-churn")
    public AnalysisRequest sample() throws IOException {
        try (var stream = new ClassPathResource("samples/request-vip-churn.json").getInputStream()) {
            return mapper.readValue(stream, AnalysisRequest.class);
        }
    }
}
