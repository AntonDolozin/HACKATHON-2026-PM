package com.hackathon.app.analytics.model;

import java.time.Instant;
import java.util.Objects;

public record Evidence(String id, String source, Instant timestamp, String component, String observation) {
    public Evidence {
        requireText(id, "id");
        requireText(source, "source");
        Objects.requireNonNull(timestamp, "timestamp is required");
        if (component != null) requireText(component, "component");
        requireText(observation, "observation");
    }

    static void requireText(String value, String field) {
        if (value == null || value.isBlank()) throw new IllegalArgumentException(field + " must not be blank");
    }
}
