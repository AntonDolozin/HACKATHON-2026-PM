package com.hackathon.app.domain;

/** Metadata for a future saved result; freshness is derived from the incident revision. */
public record AnalysisVersion(String incidentId, long dataRevision) {
    public AnalysisVersion {
        if (incidentId == null || incidentId.isBlank()) throw new IllegalArgumentException("incidentId is required");
        if (dataRevision < 1) throw new IllegalArgumentException("dataRevision must be positive");
    }

    public boolean isCurrent(long currentDataRevision) {
        if (currentDataRevision < 1) throw new IllegalArgumentException("current revision must be positive");
        return dataRevision == currentDataRevision;
    }
}
