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
    void bothRoutesReachTheSeparatePythonService() throws Exception {
        for (String operation : new String[]{"statistics", "predictions"}) {
            python.expect(requestTo("http://127.0.0.1:8001/v1/" + operation))
                    .andExpect(method(HttpMethod.POST))
                    .andExpect(header("Content-Length", "21"))
                    .andExpect(org.springframework.test.web.client.match.MockRestRequestMatchers.content().json("{\"data\":{\"sample\":1}}"))
                    .andRespond(withStatus(HttpStatus.NOT_IMPLEMENTED)
                            .contentType(MediaType.APPLICATION_JSON)
                            .body("{\"code\":\"NOT_IMPLEMENTED\"}"));
        }
        for (String operation : new String[]{"statistics", "predictions"}) {
            mvc.perform(post("/api/" + operation).contentType(MediaType.APPLICATION_JSON)
                            .content("{\"data\":{\"sample\":1}}"))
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
        for (String body : new String[]{"{}", "{\"data\":null}", "{\"data\":[]}"}) {
            mvc.perform(post("/api/statistics").contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isBadRequest());
        }
    }
}
