package com.hackathon.app.domain;

import com.hackathon.app.analytics.model.AnalysisData;
import com.hackathon.app.analytics.model.AnalysisData.InitialHypothesis;
import com.hackathon.app.analytics.model.AnalysisData.Source;
import com.hackathon.app.analytics.model.Evidence;

import java.time.Instant;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/**
 * An incident: symptoms, the obvious explanation to test ({@code initialHypothesis}) and the collected data,
 * either as single {@code evidence} items or as whole {@code sources} (tables of records).
 * {@code revision} grows with every data change, so analysis results can be tied to the exact data they used.
 * Evidence IDs and source record IDs share one namespace, because analysis results cite both the same way.
 */
public record Incident(String id, String title, List<String> symptoms, InitialHypothesis initialHypothesis,
                       List<Evidence> evidence, List<Source> sources,
                       long revision, Instant createdAt, Instant updatedAt) {
    private static final Pattern ID_FORMAT = Pattern.compile("[A-Za-z0-9_-]{1,64}");

    public Incident {
        requireValidId(id);
        requireText(title, "title");
        symptoms = symptoms == null ? List.of() : List.copyOf(symptoms);
        symptoms.forEach(value -> requireText(value, "symptom"));
        evidence = evidence == null ? List.of() : List.copyOf(evidence);
        sources = sources == null ? List.of() : List.copyOf(sources);
        var sourceIds = new HashSet<String>();
        for (Source source : sources) {
            if (!sourceIds.add(source.id())) throw new IllegalArgumentException("Source IDs must be unique");
        }
        var dataIds = new HashSet<String>();
        for (String dataId : (Iterable<String>) dataIds(evidence, sources)::iterator) {
            if (!dataIds.add(dataId)) {
                throw new IllegalArgumentException("Evidence and source record IDs must be unique: " + dataId);
            }
        }
        if (revision < 1) throw new IllegalArgumentException("revision must be positive");
        Objects.requireNonNull(createdAt, "createdAt is required");
        Objects.requireNonNull(updatedAt, "updatedAt is required");
    }

    public static Incident create(String id, String title, List<String> symptoms, InitialHypothesis initialHypothesis,
                                  List<Evidence> evidence, List<Source> sources, Instant now) {
        return new Incident(id, title, symptoms, initialHypothesis, evidence, sources, 1, now, now);
    }

    /** Returns a copy with the evidence appended and the revision increased. */
    public Incident withEvidence(Evidence item, Instant now) {
        Objects.requireNonNull(item, "evidence is required");
        var updated = new ArrayList<>(evidence);
        updated.add(item);
        return new Incident(id, title, symptoms, initialHypothesis, updated, sources, revision + 1, createdAt, now);
    }

    /** Returns a copy with the source appended and the revision increased. */
    public Incident withSource(Source source, Instant now) {
        Objects.requireNonNull(source, "source is required");
        var updated = new ArrayList<>(sources);
        updated.add(source);
        return new Incident(id, title, symptoms, initialHypothesis, evidence, updated, revision + 1, createdAt, now);
    }

    public boolean hasSource(String sourceId) {
        return sources.stream().anyMatch(source -> source.id().equals(sourceId));
    }

    /** IDs from {@code candidates} that are already used by evidence or source records. */
    public Set<String> clashingDataIds(Stream<String> candidates) {
        Set<String> existing = new HashSet<>(dataIds(evidence, sources).toList());
        return candidates.filter(existing::contains).collect(java.util.stream.Collectors.toCollection(java.util.TreeSet::new));
    }

    public AnalysisData toAnalysisData() {
        return new AnalysisData(id, symptoms, evidence, title, initialHypothesis, sources, null);
    }

    /** IDs become part of Redis keys, so only a safe character set is allowed. */
    public static void requireValidId(String id) {
        if (id == null || !ID_FORMAT.matcher(id).matches()) {
            throw new IllegalArgumentException("Incident ID must be 1-64 characters: letters, digits, '-' or '_'");
        }
    }

    public static Stream<String> recordIds(Source source) {
        return source.records().stream().map(record -> record.get("id").textValue());
    }

    private static Stream<String> dataIds(List<Evidence> evidence, List<Source> sources) {
        return Stream.concat(evidence.stream().map(Evidence::id), sources.stream().flatMap(Incident::recordIds));
    }

    private static void requireText(String value, String field) {
        if (value == null || value.isBlank()) throw new IllegalArgumentException(field + " must not be blank");
    }
}
