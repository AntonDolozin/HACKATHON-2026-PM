package com.hackathon.app;

import com.hackathon.app.server.webservice.ReadinessController;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.MediaType;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;

class ReadinessControllerTest {
    @Test
    void dependenciesMustAnswerCorrectlyAndDemoModeIsVisible() {
        var redis = mock(StringRedisTemplate.class);
        var python = new RestTemplate();
        var server = MockRestServiceServer.bindTo(python).build();
        var controller = new ReadinessController(redis, python);
        when(redis.execute(any(RedisCallback.class))).thenReturn("PONG");
        server.expect(requestTo("/health")).andRespond(withSuccess(
                "{\"status\":\"ok\",\"service\":\"python-analytics\",\"mode\":\"mock\"}", MediaType.APPLICATION_JSON));
        var result = controller.ready();
        assertEquals(200, result.getStatusCode().value());
        org.junit.jupiter.api.Assertions.assertTrue(result.getBody().toString().contains("mode=mock"));
        server.verify();
    }

    @Test
    void failedRedisAndMalformedPythonHealthAreNotReady() {
        var redis = mock(StringRedisTemplate.class);
        var python = new RestTemplate();
        var server = MockRestServiceServer.bindTo(python).build();
        when(redis.execute(any(RedisCallback.class))).thenThrow(new IllegalStateException("offline"));
        server.expect(requestTo("/health")).andRespond(withSuccess("{}", MediaType.APPLICATION_JSON));
        assertEquals(503, new ReadinessController(redis, python).ready().getStatusCode().value());
        server.verify();
    }
}
