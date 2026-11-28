package com.hackathon.app.repository;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Objects;

/** Shared key convention for incident/result persistence; performs no Redis operations. */
public final class RedisKeys {
    public static final Duration ANALYSIS_TTL = Duration.ofHours(24);
    public enum AnalysisKind { STATISTICS, PREDICTION }
    private RedisKeys() {}

    private static String segment(String incidentId) {
        if (incidentId == null || incidentId.isBlank()) throw new IllegalArgumentException("incidentId is required");
        return URLEncoder.encode(incidentId, StandardCharsets.UTF_8);
    }

    public static String incident(String incidentId) {
        return "incident:" + segment(incidentId);
    }

    public static String analysis(String incidentId, long revision, AnalysisKind kind) {
        if (revision < 1) throw new IllegalArgumentException("revision must be positive");
        Objects.requireNonNull(kind, "kind is required");
        String operation = kind == AnalysisKind.STATISTICS ? "statistics" : "diagnosis";
        return "analysis:" + segment(incidentId) + ":" + revision + ":" + operation;
    }

    public static String index() { return "incidents"; }
    public static String orderedIndex() { return "incidents:created:v1"; }
    public static String sequence() { return "incident:seq"; }

    public static String analysis(String incidentId, long revision, com.hackathon.app.domain.AnalysisKind kind) {
        Objects.requireNonNull(kind, "kind is required");
        return analysis(incidentId, revision, switch (kind) {
            case STATISTICS -> AnalysisKind.STATISTICS;
            case DIAGNOSIS -> AnalysisKind.PREDICTION;
        });
    }
}
