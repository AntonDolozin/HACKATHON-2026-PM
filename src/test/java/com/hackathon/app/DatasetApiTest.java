package com.hackathon.app;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.client.RestTemplate;

import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class DatasetApiTest {
    private static final String CATALOG = """
            {"datasets":[{"id":"claims","file":"claims.csv","format":"csv","supported":true,
             "reason":null,"sizeBytes":1024,"rows":60,"columns":["amount","is_fraud"]}]}""";
    private static final String REQUEST = """
            {"data":{"title":"Dataset review: claims","symptoms":["60 rows sampled."],
             "sources":[{"id":"dataset","name":"claims",
              "description":"dataset:claims;rows=1/60;target=is_fraud;timestamp=synthetic",
              "records":[{"id":"S-0001","timestamp":"2026-01-01T00:00:00Z","amount":10.0,"is_fraud":0}]}]}}""";

    @Autowired MockMvc mvc;
    @Autowired RestTemplate analyticsRestTemplate;
    MockRestServiceServer python;

    @BeforeEach
    void setUp() {
        python = MockRestServiceServer.bindTo(analyticsRestTemplate).build();
    }

    @Test
    void catalogIsProxiedFromTheAnalyticsService() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/datasets"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess(CATALOG, MediaType.APPLICATION_JSON));
        mvc.perform(get("/api/datasets"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.datasets[0].id").value("claims"))
                .andExpect(jsonPath("$.datasets[0].supported").value(true));
        python.verify();
    }

    @Test
    void datasetSampleBecomesAnAnalysisRequest() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/datasets/request"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath("$.targetKind").value("categorical"))
                .andRespond(withSuccess(REQUEST, MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/datasets/request").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"dataset\":\"claims\",\"limit\":50,\"target\":\"is_fraud\",\"targetKind\":\"categorical\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.sources[0].records[0].amount").value(10.0));
        python.verify();
    }

    @Test
    void omittedLimitUsesTheSameDefaultAsPython() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/datasets/request"))
                .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.jsonPath("$.limit").value(300))
                .andRespond(withSuccess(REQUEST, MediaType.APPLICATION_JSON));
        mvc.perform(post("/api/datasets/request").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"dataset\":\"claims\"}"))
                .andExpect(status().isOk());
        python.verify();
    }

    @Test
    void blankDatasetAndOutOfRangeLimitAreRejectedBeforeTheGateway() throws Exception {
        mvc.perform(post("/api/datasets/request").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"dataset\":\"claims\",\"targetKind\":\"guess\"}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/datasets/request").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"dataset\":\"  \"}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/datasets/request").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"dataset\":\"claims\",\"limit\":5000}"))
                .andExpect(status().isBadRequest());
    }
    @Test
    void missingDatasetKeepsNotFoundAndLocalRequestId() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/datasets/request"))
                .andRespond(org.springframework.test.web.client.response.MockRestResponseCreators
                        .withStatus(org.springframework.http.HttpStatus.NOT_FOUND)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"code\":\"DATASET_NOT_FOUND\",\"message\":\"Unknown dataset\",\"details\":[],\"requestId\":\"upstream\"}"));
        mvc.perform(post("/api/datasets/request").header("X-Request-Id", "review-request")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"dataset\":\"missing\"}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("DATASET_NOT_FOUND"))
                .andExpect(jsonPath("$.requestId").value("review-request"));
        python.verify();
    }

    @Test
    void unknownUpstreamRouteStillReportsGatewayFailure() throws Exception {
        python.expect(requestTo("http://127.0.0.1:8001/v1/datasets"))
                .andRespond(org.springframework.test.web.client.response.MockRestResponseCreators
                        .withStatus(org.springframework.http.HttpStatus.NOT_FOUND));
        mvc.perform(get("/api/datasets")).andExpect(status().isBadGateway());
        python.verify();
    }

}
