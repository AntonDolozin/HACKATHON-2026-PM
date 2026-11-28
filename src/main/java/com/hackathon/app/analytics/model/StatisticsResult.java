package com.hackathon.app.analytics.model;

import java.time.Instant;
import java.util.List;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Statistics computed by the Python service (live) or a labelled fixture (mock); {@code meta.mode} says which. */
public record StatisticsResult(String contractVersion, String incidentId, List<Observation> observations,
                               DataQuality dataQuality, List<TimelineEntry> timeline,
                               List<SourceSummary> sources, ResultMeta meta) {
    public record Observation(String id, String description, String kind, String statement, String metric,
                              Double value, Double baseline, Double strength, List<String> evidenceIds) {}
    public record DataQuality(int inputCount, List<String> missingFields, List<String> duplicateIds, List<QualityIssue> issues) {}
    public record QualityIssue(String sourceId, String severity, String description) {}
    public record TimelineEntry(Instant timestamp, String description, String sourceId, String label, List<String> evidenceIds) {}
    public record TimeRange(@JsonProperty("from") Instant from, Instant to) {}
    public record SourceSummary(String id, int recordCount, TimeRange timeRange, int duplicateCount, double missingRate) {}
}
