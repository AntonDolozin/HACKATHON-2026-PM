package com.hackathon.app;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestTemplate;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.analytics.model.DiagnosisResult;

import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.header;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class ApplicationSkeletonTest {
    @Autowired MockMvc mvc;
    @Autowired ObjectMapper objectMapper;
    @Autowired RestTemplate analyticsRestTemplate;
    @Autowired StringRedisTemplate redisTemplate;
    MockRestServiceServer python;

    @BeforeEach
    void setUp() {
        python = MockRestServiceServer.bindTo(analyticsRestTemplate).build();
    }

    @AfterEach
    void verifyPythonCalls() {
        python.verify();
    }

    @Test
    void shellStartsWithoutRedisOrPython() throws Exception {
        assertNotNull(redisTemplate);
        mvc.perform(get("/api/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"));
        for (String page : new String[]{"/", "/statistics", "/predictions"}) {
            mvc.perform(get(page)).andExpect(status().isOk())
                    .andExpect(content().contentTypeCompatibleWith(MediaType.TEXT_HTML));
        }
    }

    @Test
    void browserWorkspaceAndSyntheticSampleAreAvailable() throws Exception {
        mvc.perform(get("/predictions")).andExpect(status().isOk())
                .andExpect(content().string(org.hamcrest.Matchers.containsString("/js/analysis.js")))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("Save &amp; analyze")));
        mvc.perform(get("/api/samples/vip-churn")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.sources.length()").value(5))
                .andExpect(jsonPath("$.data.sources[0].records.length()").value(8))
                .andExpect(jsonPath("$.data.initialHypothesis.title").value("A competitor raised its savings rates"));
    }

    @Test
    void bothRoutesReachTheSeparatePythonService() throws Exception {
        String payload = example("analysis-request.json");
        int wireLength = objectMapper.writeValueAsBytes(objectMapper.readValue(payload, AnalysisRequest.class)).length;
        for (String operation : new String[]{"statistics", "predictions"}) {
            python.expect(requestTo("http://127.0.0.1:8001/v1/" + operation))
                    .andExpect(method(HttpMethod.POST))
                    .andExpect(header("Content-Length", String.valueOf(wireLength)))
                    .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content().json(payload))
                    .andRespond(withStatus(HttpStatus.NOT_IMPLEMENTED)
                            .contentType(MediaType.APPLICATION_JSON)
                            .body("{\"code\":\"NOT_IMPLEMENTED\"}"));
        }
        for (String operation : new String[]{"statistics", "predictions"}) {
            mvc.perform(post("/api/" + operation).contentType(MediaType.APPLICATION_JSON)
                            .content(payload))
                    .andExpect(status().isNotImplemented())
                    .andExpect(jsonPath("$.code").value("NOT_IMPLEMENTED"));
        }
    }

    @Test
    void unavailablePythonReturns503() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andRespond(withException(new IOException("offline")));
        mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{}}"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("ANALYTICS_UNAVAILABLE"));
    }

    @Test
    void invalidRequestsDoNotReachPython() throws Exception {
        for (String body : new String[]{"{}", "{\"data\":null}", "{\"data\":[]}", "{\"data\":{\"unknown\":1}}", "{\"data\":{\"incidentId\":\" \"}}"}) {
            mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isBadRequest());
        }
    }

    @Test
    void sharedExamplesDeserializeIntoTypedModels() throws Exception {
        AnalysisRequest request = objectMapper.readValue(example("analysis-request.json"), AnalysisRequest.class);
        org.junit.jupiter.api.Assertions.assertEquals("E1", request.data().evidence().getFirst().id());
        StatisticsResult statistics = objectMapper.readValue(example("statistics-result.json"), StatisticsResult.class);
        org.junit.jupiter.api.Assertions.assertEquals(1, statistics.dataQuality().inputCount());
        DiagnosisResult diagnosis = objectMapper.readValue(example("diagnosis-result.json"), DiagnosisResult.class);
        org.junit.jupiter.api.Assertions.assertEquals(DiagnosisResult.Status.INSUFFICIENT_DATA, diagnosis.status());
    }

    @Test
    void typedSuccessResponsesUseTheSharedContract() throws Exception {
        for (String operation : new String[]{"statistics", "predictions"}) {
            String resultFile = operation.equals("statistics") ? "statistics-result.json" : "diagnosis-result.json";
            python.expect(requestTo("http://127.0.0.1:8001/v1/" + operation))
                    .andRespond(withSuccess(example(resultFile), MediaType.APPLICATION_JSON));
        }
        for (String operation : new String[]{"statistics", "predictions"}) {
            mvc.perform(post("/api/" + operation).contentType(MediaType.APPLICATION_JSON)
                            .content(example("analysis-request.json")))
                    .andExpect(status().isOk()).andExpect(jsonPath("$.incidentId").value("INC-001"));
        }
    }

    @Test
    void emptyEnvelopeStillReachesBothStubs() throws Exception {
        for (String operation : new String[]{"statistics", "predictions"}) {
            python.expect(requestTo("http://127.0.0.1:8001/v1/" + operation))
                    .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content().json("{\"data\":{}}"))
                    .andRespond(withStatus(HttpStatus.NOT_IMPLEMENTED));
        }
        for (String operation : new String[]{"statistics", "predictions"}) {
            mvc.perform(post("/api/" + operation).contentType(MediaType.APPLICATION_JSON).content("{\"data\":{}}"))
                    .andExpect(status().isNotImplemented());
        }
    }

    private String example(String name) throws IOException {
        try (var stream = getClass().getResourceAsStream("/contracts/" + name)) {
            if (stream == null) throw new IOException("Missing shared contract example: " + name);
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }
}
