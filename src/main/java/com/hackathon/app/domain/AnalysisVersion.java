package com.hackathon.app.domain;

/** The incident revision a stored result was computed from; a result is current only while the revision matches. */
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
