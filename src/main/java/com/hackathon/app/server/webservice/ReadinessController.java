package com.hackathon.app.server.webservice;

import com.fasterxml.jackson.databind.JsonNode;
import com.hackathon.app.analytics.AnalyticsContract;
import com.hackathon.app.config.ServiceMetadata;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;
import java.util.LinkedHashMap;
import java.util.Map;

/** Checks dependencies and explicit contract mismatches; missing peer metadata is reported as unknown. */
@RestController
public class ReadinessController {
    private final StringRedisTemplate redis;
    private final RestTemplate python;
    private final ServiceMetadata metadata;

    public ReadinessController(StringRedisTemplate redis,
            @Qualifier("analyticsHealthRestTemplate") RestTemplate python, ServiceMetadata metadata) {
        this.redis = redis;
        this.python = python;
        this.metadata = metadata;
    }

    @GetMapping("/api/health/ready")
    public ResponseEntity<Map<String, Object>> ready() {
        boolean redisUp;
        try {
            redisUp = "PONG".equals(redis.execute((RedisCallback<String>) connection -> connection.ping()));
        } catch (Exception error) { redisUp = false; }
        boolean pythonUp = false;
        String mode = "unknown";
        String contractVersion = "unknown";
        String contractStatus = "UNKNOWN";
        ServiceMetadata.Build pythonBuild = new ServiceMetadata.Build("unknown", "unknown", "unknown");
        try {
            JsonNode health = python.getForObject("/health", JsonNode.class);
            pythonUp = health != null && "ok".equals(health.path("status").asText())
                    && "python-analytics".equals(health.path("service").asText());
            if (pythonUp) {
                mode = health.path("mode").asText("unknown");
                pythonBuild = ServiceMetadata.peerBuild(health.path("build"));
                if (health.hasNonNull("contractVersion")) {
                    contractVersion = health.path("contractVersion").isTextual()
                            ? health.path("contractVersion").textValue() : "invalid";
                    contractStatus = AnalyticsContract.supports(contractVersion) ? "MATCH" : "MISMATCH";
                }
            }
        } catch (Exception ignored) { }
        boolean compatible = !"MISMATCH".equals(contractStatus);
        boolean ready = redisUp && pythonUp && compatible;
        Map<String, Object> peer = new LinkedHashMap<>();
        peer.put("status", !pythonUp ? "DOWN" : compatible ? "UP" : "INCOMPATIBLE");
        peer.put("mode", mode);
        peer.put("contractVersion", contractVersion);
        peer.put("expectedContractVersion", AnalyticsContract.VERSION);
        peer.put("contractStatus", contractStatus);
        peer.put("build", pythonBuild);
        return ResponseEntity.status(ready ? 200 : 503).body(Map.of(
                "status", ready ? "UP" : "DOWN", "build", metadata.build(),
                "contractVersion", AnalyticsContract.VERSION,
                "components", Map.of("redis", Map.of("status", redisUp ? "UP" : "DOWN"), "python", peer)));
    }
}
