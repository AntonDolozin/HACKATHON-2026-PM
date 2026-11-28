package com.hackathon.app.server.webservice;

import com.hackathon.app.analytics.AnalyticsContract;
import com.hackathon.app.config.ServiceMetadata;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import java.util.Map;

@RestController
public class HealthController {
    private final ServiceMetadata metadata;

    public HealthController(ServiceMetadata metadata) { this.metadata = metadata; }

    @GetMapping("/api/health")
    public Map<String, Object> health() {
        return Map.of("status", "ok", "service", "application",
                "contractVersion", AnalyticsContract.VERSION, "build", metadata.build());
    }
}
