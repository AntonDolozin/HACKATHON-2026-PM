package com.hackathon.app.analytics.model;

import java.time.Instant;
import java.util.List;

/** Result contract only; statistics calculation is not implemented. */
public record StatisticsResult(String incidentId, List<Observation> observations,
                               DataQuality dataQuality, List<TimelineEntry> timeline) {
    public record Observation(String id, String description, List<String> evidenceIds) {}
    public record DataQuality(int inputCount, List<String> missingFields, List<String> duplicateIds) {}
    public record TimelineEntry(Instant timestamp, String description, List<String> evidenceIds) {}
}
