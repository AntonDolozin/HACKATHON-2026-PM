package com.hackathon.app.domain;

import com.hackathon.app.analytics.model.AnalysisData;
import com.hackathon.app.analytics.model.Evidence;

import java.time.Instant;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.regex.Pattern;

/**
 * An incident with its symptoms and collected evidence.
 * {@code revision} grows with every evidence change, so analysis results can be tied to the exact data they used.
 */
public record Incident(String id, String title, List<String> symptoms, List<Evidence> evidence,
                       long revision, Instant createdAt, Instant updatedAt) {
    private static final Pattern ID_FORMAT = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    public Incident {
        requireValidId(id);
        requireText(title, "title");
        symptoms = symptoms == null ? List.of() : List.copyOf(symptoms);
        symptoms.forEach(value -> requireText(value, "symptom"));
        evidence = evidence == null ? List.of() : List.copyOf(evidence);
        var ids = new HashSet<String>();
        for (Evidence item : evidence) {
            if (!ids.add(item.id())) throw new IllegalArgumentException("Evidence IDs must be unique");
        }
        if (revision < 1) throw new IllegalArgumentException("revision must be positive");
        Objects.requireNonNull(createdAt, "createdAt is required");
        Objects.requireNonNull(updatedAt, "updatedAt is required");
    }

    public static Incident create(String id, String title, List<String> symptoms, List<Evidence> evidence, Instant now) {
        return new Incident(id, title, symptoms, evidence, 1, now, now);
    }

    /** Returns a copy with the evidence appended and the revision increased. */
    public Incident withEvidence(Evidence item, Instant now) {
        Objects.requireNonNull(item, "evidence is required");
        if (hasEvidence(item.id())) throw new IllegalStateException("Evidence " + item.id() + " already exists");
        var updated = new ArrayList<>(evidence);
        updated.add(item);
        return new Incident(id, title, symptoms, updated, revision + 1, createdAt, now);
    }

    public boolean hasEvidence(String evidenceId) {
        return evidence.stream().anyMatch(item -> item.id().equals(evidenceId));
    }

    public AnalysisData toAnalysisData() {
        return new AnalysisData(id, symptoms, evidence, null, null, List.of(), null);
    }

    /** IDs become part of Redis keys, so only a safe character set is allowed. */
    public static void requireValidId(String id) {
        if (id == null || !ID_FORMAT.matcher(id).matches()) {
            throw new IllegalArgumentException("Incident ID must be 1-64 characters: letters, digits, '-' or '_'");
        }
    }

    private static void requireText(String value, String field) {
        if (value == null || value.isBlank()) throw new IllegalArgumentException(field + " must not be blank");
    }
}
