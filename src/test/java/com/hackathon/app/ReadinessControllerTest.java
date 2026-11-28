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
        var controller = new ReadinessController(redis, python, metadata());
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
        assertEquals(503, new ReadinessController(redis, python, metadata()).ready().getStatusCode().value());
        server.verify();
    }

    @Test
    void anExplicitContractMismatchIsNotReady() {
        var redis = mock(StringRedisTemplate.class);
        var python = new RestTemplate();
        var server = MockRestServiceServer.bindTo(python).build();
        when(redis.execute(any(RedisCallback.class))).thenReturn("PONG");
        server.expect(requestTo("/health")).andRespond(withSuccess(
                "{\"status\":\"ok\",\"service\":\"python-analytics\",\"mode\":\"live\",\"contractVersion\":\"9.9\"}", MediaType.APPLICATION_JSON));
        var result = new ReadinessController(redis, python, metadata()).ready();
        assertEquals(503, result.getStatusCode().value());
        org.junit.jupiter.api.Assertions.assertTrue(result.getBody().toString().contains("contractStatus=MISMATCH"));
        server.verify();
    }

    @Test
    void compatiblePeerMetadataIsVisibleWithoutChangingMode() {
        var redis = mock(StringRedisTemplate.class);
        var python = new RestTemplate();
        var server = MockRestServiceServer.bindTo(python).build();
        when(redis.execute(any(RedisCallback.class))).thenReturn("PONG");
        server.expect(requestTo("/health")).andRespond(withSuccess(
                "{\"status\":\"ok\",\"service\":\"python-analytics\",\"mode\":\"live\",\"contractVersion\":\"0.1\","
                        + "\"build\":{\"version\":\"0.1.0\",\"commit\":\"" + "a".repeat(40) + "\",\"sourceState\":\"clean\"}}", MediaType.APPLICATION_JSON));
        var result = new ReadinessController(redis, python, metadata()).ready();
        assertEquals(200, result.getStatusCode().value());
        org.junit.jupiter.api.Assertions.assertTrue(result.getBody().toString().contains("contractStatus=MATCH"));
        org.junit.jupiter.api.Assertions.assertTrue(result.getBody().toString().contains("mode=live"));
        org.junit.jupiter.api.Assertions.assertTrue(result.getBody().toString().contains("a".repeat(40)));
        server.verify();
    }

    private static com.hackathon.app.config.ServiceMetadata metadata() {
        var factory = new org.springframework.beans.factory.support.DefaultListableBeanFactory();
        return new com.hackathon.app.config.ServiceMetadata(
                factory.getBeanProvider(org.springframework.boot.info.BuildProperties.class),
                factory.getBeanProvider(org.springframework.boot.info.GitProperties.class));
    }
}
