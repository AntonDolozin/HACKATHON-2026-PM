package com.hackathon.app.repository;

import com.hackathon.app.domain.AnalysisKind;
import com.hackathon.app.domain.Incident;

import java.util.Optional;

public interface IncidentRepository {
    Optional<Incident> findById(String id);

    /** At most limit incidents after the opaque cursor, oldest first. */
    IncidentPage findPage(int limit, String after);

    /** Generates a new ID such as {@code INC-001}. */
    String nextId();

    /** Stores a new incident. Returns {@code false} if the ID is already taken. */
    boolean create(Incident incident);

    /**
     * Replaces the stored incident only if its revision is still {@code expectedRevision}.
     * Returns {@code false} when someone else changed it in the meantime.
     */
    boolean replace(Incident incident, long expectedRevision);

    <T> void saveResult(String incidentId, long revision, AnalysisKind kind, T result);

    <T> Optional<T> findResult(String incidentId, long revision, AnalysisKind kind, Class<T> type);
}
