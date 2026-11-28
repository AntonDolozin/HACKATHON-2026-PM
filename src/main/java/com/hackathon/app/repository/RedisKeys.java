package com.hackathon.app.repository;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Objects;

/** Shared storage convention only; this class performs no Redis operations. */
public final class RedisKeys {
    public static final Duration ANALYSIS_TTL = Duration.ofHours(24);
    private static final String PREFIX = "hackathon:v1:";
    public enum AnalysisKind { STATISTICS, PREDICTION }
    private RedisKeys() {}

    private static String tag(String incidentId) {
        if (incidentId == null || incidentId.isBlank()) throw new IllegalArgumentException("incidentId is required");
        return "{" + URLEncoder.encode(incidentId, StandardCharsets.UTF_8) + "}";
    }

    public static String incident(String incidentId) {
        return PREFIX + "incident:" + tag(incidentId);
    }

    public static String analysis(String incidentId, long revision, AnalysisKind kind) {
        if (revision < 1) throw new IllegalArgumentException("revision must be positive");
        Objects.requireNonNull(kind, "kind is required");
        String operation = kind == AnalysisKind.STATISTICS ? "statistics" : "prediction";
        return PREFIX + "analysis:" + tag(incidentId) + ":r" + revision + ":" + operation;
    }
}
