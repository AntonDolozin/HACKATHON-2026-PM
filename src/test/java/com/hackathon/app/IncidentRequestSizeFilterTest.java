package com.hackathon.app;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hackathon.app.server.IncidentRequestSizeFilter;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import java.util.concurrent.atomic.AtomicBoolean;
import static org.junit.jupiter.api.Assertions.*;

class IncidentRequestSizeFilterTest {
    @Test void unknownLengthBodiesCannotBypassTheStreamingLimit() throws Exception {
        var request = new MockHttpServletRequest("POST", "/api/incidents/INC-1/evidence") {
            @Override public long getContentLengthLong() { return -1; }
            @Override public int getContentLength() { return -1; }
        };
        request.setContent(new byte[65]);
        var response = new MockHttpServletResponse();
        var reached = new AtomicBoolean();
        new IncidentRequestSizeFilter(new ObjectMapper(), 64).doFilter(request, response,
                (req, res) -> reached.set(true));
        assertEquals(413, response.getStatus());
        assertFalse(reached.get());
        assertTrue(response.getContentAsString().contains("PAYLOAD_TOO_LARGE"));
    }

    @Test void bodyAtTheLimitReachesTheControllerUnchanged() throws Exception {
        var request = new MockHttpServletRequest("POST", "/api/incidents");
        byte[] body = "{\"title\":\"ok\"}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        request.setContent(body);
        new IncidentRequestSizeFilter(new ObjectMapper(), body.length).doFilter(request,
                new MockHttpServletResponse(), (req, res) -> assertArrayEquals(body, req.getInputStream().readAllBytes()));
    }
}
