package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;
import java.util.Map;

/** Dependency availability only; a mock/stub response is not model readiness. */
@RestController
public class ReadinessController {
    private final StringRedisTemplate redis;
    private final RestTemplate python;

    public ReadinessController(StringRedisTemplate redis,
            @Qualifier("analyticsHealthRestTemplate") RestTemplate python) {
        this.redis = redis;
        this.python = python;
    }

    @GetMapping("/api/health/ready")
    public ResponseEntity<Map<String, Object>> ready() {
        boolean redisUp;
        try {
            redisUp = "PONG".equals(redis.execute((RedisCallback<String>) connection -> connection.ping()));
        } catch (Exception error) { redisUp = false; }
        boolean pythonUp = false;
        String mode = "unknown";
        try {
            JsonNode health = python.getForObject("/health", JsonNode.class);
            pythonUp = health != null && "ok".equals(health.path("status").asText())
                    && "python-analytics".equals(health.path("service").asText());
            if (pythonUp) mode = health.path("mode").asText("unknown");
        } catch (Exception ignored) { }
        boolean ready = redisUp && pythonUp;
        return ResponseEntity.status(ready ? 200 : 503).body(Map.of(
                "status", ready ? "UP" : "DOWN",
                "components", Map.of("redis", Map.of("status", redisUp ? "UP" : "DOWN"),
                                     "python", Map.of("status", pythonUp ? "UP" : "DOWN", "mode", mode))));
    }
}
