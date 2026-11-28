package com.hackathon.app;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestTemplate;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class IncidentApiTest {
    private static final String EVIDENCE_E1 = """
            {"id":"E1","source":"application-log","timestamp":"2026-11-28T12:00:00Z",
             "component":"api","observation":"The number of retries increased"}""";
    private static final String EVIDENCE_E2 = """
            {"id":"E2","source":"change-history","timestamp":"2026-11-28T11:55:00Z",
             "observation":"Retry limit raised from 3 to 10"}""";

    @TestConfiguration
    static class Config {
        @Bean @Primary
        InMemoryIncidentRepository inMemoryIncidentRepository() {
            return new InMemoryIncidentRepository();
        }
    }

    @Autowired MockMvc mvc;
    @Autowired RestTemplate analyticsRestTemplate;
    @Autowired InMemoryIncidentRepository repository;
    @Autowired ObjectMapper objectMapper;
    MockRestServiceServer python;

    @BeforeEach
    void setUp() {
        repository.clear();
        python = MockRestServiceServer.bindTo(analyticsRestTemplate).build();
    }

    @AfterEach
    void verifyPythonCalls() {
        python.verify();
    }

    @Test
    void createListAndGetIncident() throws Exception {
        createIncident("""
                {"title":"Slow API","symptoms":["High response time"],"evidence":[%s]}""".formatted(EVIDENCE_E1))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost/api/incidents/INC-001"))
                .andExpect(jsonPath("$.id").value("INC-001"))
                .andExpect(jsonPath("$.revision").value(1))
                .andExpect(jsonPath("$.evidence[0].timestamp").value("2026-11-28T12:00:00Z"));

        mvc.perform(get("/api/incidents")).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value("INC-001"));
        mvc.perform(get("/api/incidents/INC-001")).andExpect(status().isOk())
                .andExpect(jsonPath("$.symptoms[0]").value("High response time"));
    }

    @Test
    void explicitIdIsKeptAndDuplicatesAreRejected() throws Exception {
        createIncident("{\"id\":\"OPS-7\",\"title\":\"Disk full\"}").andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value("OPS-7"));
        createIncident("{\"id\":\"OPS-7\",\"title\":\"Again\"}").andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("INCIDENT_CONFLICT"));
    }

    @Test
    void invalidInputIsRejected() throws Exception {
        for (String body : new String[]{"{}", "{\"title\":\" \"}", "{\"id\":\"bad id\",\"title\":\"x\"}",
                "{\"title\":\"x\",\"unknown\":1}",
                "{\"title\":\"x\",\"evidence\":[%s,%s]}".formatted(EVIDENCE_E1, EVIDENCE_E1)}) {
            createIncident(body).andExpect(status().isBadRequest());
        }
        mvc.perform(get("/api/incidents/bad%20id")).andExpect(status().isBadRequest());
    }

    @Test
    void unknownIncidentReturns404() throws Exception {
        mvc.perform(get("/api/incidents/INC-404").header("X-Request-Id", "incident-missing-001")).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("INCIDENT_NOT_FOUND"))
                .andExpect(jsonPath("$.details").isArray())
                .andExpect(jsonPath("$.requestId").value("incident-missing-001"))
                .andExpect(header().string("X-Request-Id", "incident-missing-001"));
        mvc.perform(post("/api/incidents/INC-404/evidence").contentType(MediaType.APPLICATION_JSON).content(EVIDENCE_E1))
                .andExpect(status().isNotFound());
        mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-404\"}}"))
                .andExpect(status().isNotFound());
    }

    @Test
    void addingEvidenceBumpsRevisionAndRejectsDuplicates() throws Exception {
        createIncident("{\"title\":\"Slow API\",\"evidence\":[%s]}".formatted(EVIDENCE_E1));
        addEvidence(EVIDENCE_E2).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(2))
                .andExpect(jsonPath("$.evidence.length()").value(2));
        addEvidence(EVIDENCE_E2).andExpect(status().isConflict());
    }

    @Test
    void analysisByIdUsesStoredEvidenceAndIsOutdatedAfterNewEvidence() throws Exception {
        createIncident("""
                {"title":"Slow API","symptoms":["High response time"],"evidence":[%s]}""".formatted(EVIDENCE_E1));

        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content()
                        .json(example("analysis-request.json")))
                .andRespond(withSuccess(example("statistics-result.json"), MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-001\"}}"))
                .andExpect(status().isOk());

        mvc.perform(get("/api/incidents/INC-001/analysis")).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(1))
                .andExpect(jsonPath("$.statistics.dataQuality.inputCount").value(1))
                .andExpect(jsonPath("$.diagnosis").value(nullValue()));

        addEvidence(EVIDENCE_E2).andExpect(status().isOk());
        mvc.perform(get("/api/incidents/INC-001/analysis")).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(2))
                .andExpect(jsonPath("$.statistics").value(nullValue()));
    }

    @Test
    void sourcesAndInitialHypothesisAreStoredAndSentToPython() throws Exception {
        ObjectNode demo = (ObjectNode) objectMapper.readTree(example("request-vip-churn.json")).get("data");
        demo.remove("mockCase");
        ObjectNode body = demo.deepCopy();
        body.remove("incidentId");
        createIncident(body.toString()).andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value("INC-001"))
                .andExpect(jsonPath("$.initialHypothesis.title").value(demo.at("/initialHypothesis/title").asText()))
                .andExpect(jsonPath("$.sources.length()").value(demo.get("sources").size()))
                .andExpect(jsonPath("$.sources[0].records[0].id").value("TX-001"));

        demo.put("incidentId", "INC-001");
        String forwarded = objectMapper.createObjectNode().set("data", demo).toString();
        python.expect(requestTo("http://127.0.0.1:8001/v1/statistics"))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content().json(forwarded))
                .andRespond(withSuccess(example("statistics-vip-churn.json"), MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-001\"}}"))
                .andExpect(status().isOk());
    }

    @Test
    void mockCaseIsForwardedWithStoredDataButNotSaved() throws Exception {
        createIncident("{\"title\":\"Slow API\",\"evidence\":[%s]}".formatted(EVIDENCE_E1));
        python.expect(requestTo("http://127.0.0.1:8001/v1/predictions"))
                .andExpect(jsonPathOnRequest("$.data.mockCase", "initial_confirmed"))
                .andExpect(jsonPathOnRequest("$.data.evidence[0].id", "E1"))
                .andRespond(withSuccess(example("diagnosis-result.json"), MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/predictions").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-001\",\"mockCase\":\"initial_confirmed\"}}"))
                .andExpect(status().isOk());
        mvc.perform(get("/api/incidents/INC-001/analysis"))
                .andExpect(jsonPath("$.diagnosis").value(nullValue()));
    }

    @Test
    void diagnosisByIdIsStoredAndOutdatedAfterEvidenceChange() throws Exception {
        createIncident("""
                {"title":"Slow API","symptoms":["High response time"],"evidence":[%s]}""".formatted(EVIDENCE_E1));

        python.expect(requestTo("http://127.0.0.1:8001/v1/predictions"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content()
                        .json(example("analysis-request.json")))
                .andRespond(withSuccess(example("diagnosis-result.json"), MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/predictions").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-001\"}}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("insufficient_data"));

        mvc.perform(get("/api/incidents/INC-001/analysis")).andExpect(status().isOk())
                .andExpect(jsonPath("$.diagnosis.status").value("insufficient_data"))
                .andExpect(jsonPath("$.diagnosis.hypotheses[0].supportingEvidenceIds[0]").value("E1"));

        addEvidence(EVIDENCE_E2).andExpect(status().isOk());
        mvc.perform(get("/api/incidents/INC-001/analysis")).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(2))
                .andExpect(jsonPath("$.diagnosis").value(nullValue()));
    }

    @Test
    void invalidPythonDiagnosisIsRejectedAndNotStored() throws Exception {
        createIncident("""
                {"title":"Slow API","symptoms":["High response time"],"evidence":[%s]}""".formatted(EVIDENCE_E1));

        python.expect(requestTo("http://127.0.0.1:8001/v1/predictions"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("""
                        {"incidentId":"INC-001","status":"completed","rootCause":"Retry configuration change",
                         "hypotheses":[{"id":"H1","title":"Retry configuration change",
                           "supportingEvidenceIds":["E404"],"contradictingEvidenceIds":[],
                           "missingInformation":[]}],
                         "explanation":"Synthetic invalid result."}""", MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/predictions").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"data\":{\"incidentId\":\"INC-001\"}}"))
                .andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.code").value("ANALYTICS_INVALID_RESULT"));

        mvc.perform(get("/api/incidents/INC-001/analysis")).andExpect(status().isOk())
                .andExpect(jsonPath("$.diagnosis").value(nullValue()));
    }

    @Test
    void addingSourceBumpsRevisionAndRejectsClashingIds() throws Exception {
        createIncident("{\"title\":\"Slow API\",\"evidence\":[%s]}".formatted(EVIDENCE_E1));
        String logs = """
                {"id":"push_log","name":"Push notification log","records":[
                 {"id":"P-1","timestamp":"2026-11-10T22:50:00Z","entityId":"C-1001","text":"Payment declined"}]}""";
        addSource(logs).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(2))
                .andExpect(jsonPath("$.sources[0].records[0].text").value("Payment declined"));
        addSource(logs).andExpect(status().isConflict());
        addSource("""
                {"id":"other","records":[{"id":"E1","timestamp":"2026-11-10T22:50:00Z"}]}""")
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("INCIDENT_CONFLICT"));
        addEvidence(EVIDENCE_E1.replace("\"E1\"", "\"P-1\"")).andExpect(status().isConflict());
        addSource("{\"id\":\"bad\",\"records\":[{\"id\":\"X\"}]}").andExpect(status().isBadRequest());
    }

    private static org.springframework.test.web.client.RequestMatcher jsonPathOnRequest(String path, String value) {
        return org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath(path).value(value);
    }

    private org.springframework.test.web.servlet.ResultActions addSource(String body) throws Exception {
        return mvc.perform(post("/api/incidents/INC-001/sources").contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private org.springframework.test.web.servlet.ResultActions createIncident(String body) throws Exception {
        return mvc.perform(post("/api/incidents").contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private org.springframework.test.web.servlet.ResultActions addEvidence(String body) throws Exception {
        return mvc.perform(post("/api/incidents/INC-001/evidence").contentType(MediaType.APPLICATION_JSON).content(body));
    }

    private String example(String name) throws IOException {
        try (var stream = getClass().getResourceAsStream("/contracts/" + name)) {
            if (stream == null) throw new IOException("Missing shared contract example: " + name);
            return new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
    }

    @Test void listsBoundedPagesAndRejectsInvalidCursors() throws Exception {
        createIncident("{\"id\":\"PAGE-1\",\"title\":\"First\"}").andExpect(status().isCreated());
        createIncident("{\"id\":\"PAGE-2\",\"title\":\"Second\"}").andExpect(status().isCreated());
        createIncident("{\"id\":\"PAGE-3\",\"title\":\"Third\"}").andExpect(status().isCreated());
        var first = mvc.perform(get("/api/incidents").param("limit", "2")).andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2))
                .andExpect(header().string("X-Page-Limit", "2"))
                .andExpect(header().exists("X-Next-Cursor")).andExpect(header().exists("Link"))
                .andExpect(jsonPath("$[0].id").value("PAGE-1")).andReturn();
        String cursor = first.getResponse().getHeader("X-Next-Cursor");
        createIncident("{\"id\":\"PAGE-4\",\"title\":\"Added between pages\"}").andExpect(status().isCreated());
        mvc.perform(get("/api/incidents").param("limit", "2").param("after", cursor))
                .andExpect(status().isOk()).andExpect(jsonPath("$.length()").value(2))
                .andExpect(jsonPath("$[0].id").value("PAGE-3")).andExpect(jsonPath("$[1].id").value("PAGE-4"))
                .andExpect(header().doesNotExist("X-Next-Cursor"));
        for (String limit : new String[]{"0", "101", "oops"})
            mvc.perform(get("/api/incidents").param("limit", limit)).andExpect(status().isBadRequest());
        mvc.perform(get("/api/incidents").param("after", "bad-cursor")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/incidents").param("after", "")).andExpect(status().isBadRequest());
    }

    @Test void oversizedIncidentBodyIsRejectedBeforeJsonParsingAndHasARequestId() throws Exception {
        mvc.perform(post("/api/incidents").header("X-Request-Id", "incident-too-big")
                .contentType(MediaType.APPLICATION_JSON).content("x".repeat(1_048_577)))
                .andExpect(status().isPayloadTooLarge()).andExpect(jsonPath("$.code").value("PAYLOAD_TOO_LARGE"))
                .andExpect(jsonPath("$.requestId").value("incident-too-big"))
                .andExpect(header().string("X-Request-Id", "incident-too-big"));
        org.junit.jupiter.api.Assertions.assertTrue(repository.findPage(50, null).items().isEmpty());
    }

    @Test void repeatedSmallEvidenceWritesCannotOverfillAnIncident() throws Exception {
        var body = objectMapper.createObjectNode().put("id", "INC-001").put("title", "Limit boundary");
        var evidence = body.putArray("evidence");
        for (int i = 0; i < 1000; i++) evidence.add(((ObjectNode) objectMapper.readTree(EVIDENCE_E1)).deepCopy().put("id", "ITEM-" + i));
        createIncident(body.toString()).andExpect(status().isCreated());
        addEvidence(EVIDENCE_E2).andExpect(status().isPayloadTooLarge())
                .andExpect(jsonPath("$.code").value("PAYLOAD_TOO_LARGE"));
        mvc.perform(get("/api/incidents/INC-001")).andExpect(status().isOk())
                .andExpect(jsonPath("$.revision").value(1)).andExpect(jsonPath("$.evidence.length()").value(1000));
    }
    @Test void theDefaultListIsBoundedEvenWithoutQueryParameters() throws Exception {
        for (int i = 0; i < 51; i++) repository.create(com.hackathon.app.domain.Incident.create(
                "DEFAULT-" + i, "List boundary", java.util.List.of(), null, java.util.List.of(),
                java.util.List.of(), java.time.Instant.parse("2026-11-28T12:00:00Z").plusSeconds(i)));
        mvc.perform(get("/api/incidents")).andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(50))
                .andExpect(header().string("X-Page-Limit", "50"))
                .andExpect(header().exists("X-Next-Cursor"));
    }
}
