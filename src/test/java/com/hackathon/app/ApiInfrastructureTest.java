package com.hackathon.app;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.ImportRequest;
import com.hackathon.app.server.RequestIdFilter;
import com.hackathon.app.server.webservice.ApiError;
import com.hackathon.app.server.webservice.AnalyticsExceptionHandler;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.slf4j.MDC;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.http.HttpStatus;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;

import static org.springframework.test.web.client.response.MockRestResponseCreators.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest
@AutoConfigureMockMvc
class ApiInfrastructureTest {
    @Autowired MockMvc mvc;
    @Autowired RestTemplate analyticsRestTemplate;
    @Autowired ObjectMapper mapper;
    MockRestServiceServer python;

    @BeforeEach void bind() { python = MockRestServiceServer.bindTo(analyticsRestTemplate).build(); }
    @AfterEach void verify() { python.verify(); assertNull(MDC.get("requestId")); }

    @Test void requestIdCrossesTheJavaPythonBoundary() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.header("X-Request-Id", "trace-java-001"))
                .andRespond(withStatus(HttpStatus.NOT_IMPLEMENTED));
        mvc.perform(post("/api/statistics").header("X-Request-Id", "trace-java-001")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"data\":{}}"))
                .andExpect(status().isNotImplemented()).andExpect(header().string("X-Request-Id", "trace-java-001"))
                .andExpect(jsonPath("$.requestId").value("trace-java-001"))
                .andExpect(jsonPath("$.details").isArray());
    }

    @Test void frameworkErrorsShareTheErrorEnvelope() throws Exception {
        var requests = List.of(
                get("/api/unknown-endpoint"), get("/api/statistics"),
                post("/api/statistics").contentType(MediaType.TEXT_PLAIN).content("bad"),
                post("/api/statistics").contentType(MediaType.APPLICATION_JSON).content("invalid"),
                post("/api/statistics").contentType(MediaType.APPLICATION_JSON).content("{\"data\":null}"));
        int[] expected = {404, 405, 415, 400, 400};
        for (int i = 0; i < requests.size(); i++) {
            var response = mvc.perform(requests.get(i).header("X-Request-Id", "error-java-001"))
                    .andExpect(status().is(expected[i])).andReturn().getResponse();
            ApiError error = mapper.readValue(response.getContentAsByteArray(), ApiError.class);
            assertNotNull(error.code()); assertNotNull(error.message()); assertNotNull(error.details());
            assertEquals("error-java-001", error.requestId());
            assertEquals(error.requestId(), response.getHeader("X-Request-Id"));
        }
    }

    @Test void missingAndInvalidIdsGenerateUuids() throws Exception {
        for (String incoming : new String[]{null, "bad id", "x".repeat(65)}) {
            var request = get("/api/health");
            if (incoming != null) request.header("X-Request-Id", incoming);
            String id = mvc.perform(request).andExpect(status().isOk()).andReturn().getResponse().getHeader("X-Request-Id");
            assertNotNull(id); UUID.fromString(id);
        }
    }

    @Test void importUsesTheTypedGatewayAndPreservesTheRequestId() throws Exception {
        String normalized = example("analysis-request.json");
        String payload = mapper.writeValueAsString(new ImportRequest("json", normalized, "INC-001"));
        python.expect(requestTo("http://127.0.0.1:8001/v1/imports"))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.header("X-Request-Id", "import-java-001"))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content().json(payload))
                .andRespond(withSuccess(normalized, MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/imports").header("X-Request-Id", "import-java-001")
                        .contentType(MediaType.APPLICATION_JSON).content(payload))
                .andExpect(status().isOk()).andExpect(jsonPath("$.data.incidentId").value("INC-001"));
    }

    @Test void pythonValidationErrorsStay400WithTheLocalRequestId() throws Exception {
        String error = mapper.writeValueAsString(new ApiError("INVALID_IMPORT", "Invalid evidence.",
                List.of(new ApiError.Detail("content", "Missing columns.")), "different-upstream-id"));
        python.expect(requestTo("http://127.0.0.1:8001/v1/imports"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON).body(error));
        mvc.perform(post("/api/imports").header("X-Request-Id", "client-trace-001")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"format\":\"csv\",\"content\":\"bad-header\"}"))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("INVALID_IMPORT"))
                .andExpect(jsonPath("$.requestId").value("client-trace-001"))
                .andExpect(jsonPath("$.details[0].field").value("content"));
    }

    @Test void backendFailuresUseTheSameEnvelope() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andRespond(withServerError());
        mvc.perform(post("/api/statistics").header("X-Request-Id", "backend-error-001")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"data\":{}}"))
                .andExpect(status().isBadGateway()).andExpect(jsonPath("$.code").value("ANALYTICS_ERROR"))
                .andExpect(jsonPath("$.requestId").value("backend-error-001"));
    }

    @Test void internalErrorsDoNotExposeExceptionMessages() throws Exception {
        MockMvc isolated = MockMvcBuilders.standaloneSetup(new BrokenController())
                .setControllerAdvice(new AnalyticsExceptionHandler(mapper)).addFilters(new RequestIdFilter()).build();
        isolated.perform(get("/api/test-failure").header("X-Request-Id", "internal-error-001"))
                .andExpect(status().isInternalServerError()).andExpect(jsonPath("$.code").value("INTERNAL_ERROR"))
                .andExpect(jsonPath("$.requestId").value("internal-error-001"))
                .andExpect(content().string(org.hamcrest.Matchers.not(org.hamcrest.Matchers.containsString("private-debug-value"))));
    }

    @Test void oversizedPayloadIsRejectedBeforeContactingPython() throws Exception {
        String payload = mapper.writeValueAsString(new ImportRequest("json", "x".repeat(1_048_576), null));
        mvc.perform(post("/api/imports").header("X-Request-Id", "size-limit-001")
                        .contentType(MediaType.APPLICATION_JSON).content(payload))
                .andExpect(status().isPayloadTooLarge()).andExpect(jsonPath("$.code").value("PAYLOAD_TOO_LARGE"))
                .andExpect(jsonPath("$.requestId").value("size-limit-001"));
    }

    @Test void incidentStorageFailureKeepsTheCommonErrorEnvelope() throws Exception {
        var repository = org.mockito.Mockito.mock(com.hackathon.app.repository.IncidentRepository.class);
        org.mockito.Mockito.when(repository.findPage(50, null)).thenThrow(new org.springframework.dao.DataAccessResourceFailureException("private Redis address"));
        var gateway = org.mockito.Mockito.mock(com.hackathon.app.analytics.AnalyticsGateway.class);
        var controller = new com.hackathon.app.server.webservice.IncidentController(
                new com.hackathon.app.service.IncidentService(repository, gateway,
                        new com.hackathon.app.service.AnalysisResultValidator(),
                        new com.hackathon.app.service.IncidentLimits(mapper, 1_048_576)));
        MockMvc isolated = MockMvcBuilders.standaloneSetup(controller)
                .setControllerAdvice(new com.hackathon.app.server.webservice.IncidentExceptionHandler(),
                        new AnalyticsExceptionHandler(mapper)).addFilters(new RequestIdFilter()).build();
        isolated.perform(get("/api/incidents").header("X-Request-Id", "storage-error-001"))
                .andExpect(status().isServiceUnavailable()).andExpect(jsonPath("$.code").value("STORAGE_UNAVAILABLE"))
                .andExpect(jsonPath("$.requestId").value("storage-error-001"))
                .andExpect(jsonPath("$.details").isArray())
                .andExpect(content().string(org.hamcrest.Matchers.not(org.hamcrest.Matchers.containsString("private Redis address"))));
    }

    @Test void sharedImportAndErrorExamplesDeserialize() throws Exception {
        assertEquals("csv", mapper.readValue(example("import-request.json"), ImportRequest.class).format());
        assertEquals("demo-request-001", mapper.readValue(example("api-error.json"), ApiError.class).requestId());
    }

    @RestController static class BrokenController {
        @GetMapping("/api/test-failure") public String fail() { throw new IllegalStateException("private-debug-value"); }
    }

    @Test void healthExposesBuildAndContractMetadataWithoutDependencies() throws Exception {
        mvc.perform(get("/api/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ok"))
                .andExpect(jsonPath("$.contractVersion").value("0.1"))
                .andExpect(jsonPath("$.build.version").isString())
                .andExpect(jsonPath("$.build.commit").isString())
                .andExpect(jsonPath("$.build.sourceState").isString());
    }

    @Test void incompatiblePythonResultIsRejectedByTheJavaApi() throws Exception {
        var result = mapper.readTree(example("statistics-result.json"));
        ((com.fasterxml.jackson.databind.node.ObjectNode) result).put("contractVersion", "9.9");
        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andRespond(withSuccess(mapper.writeValueAsString(result), MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/statistics").header("X-Request-Id", "contract-mismatch-001")
                        .contentType(MediaType.APPLICATION_JSON).content(example("analysis-request.json")))
                .andExpect(status().isBadGateway()).andExpect(jsonPath("$.code").value("ANALYTICS_INVALID_RESULT"))
                .andExpect(jsonPath("$.requestId").value("contract-mismatch-001"));
    }

    private String example(String name) throws IOException {
        try (var stream = getClass().getResourceAsStream("/contracts/" + name)) {
            if (stream == null) throw new IOException("Missing example: " + name);
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }
}
