package com.hackathon.app.analytics.model;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.util.List;
import java.util.HashSet;
import java.util.Map;
import java.time.OffsetDateTime;
import com.fasterxml.jackson.databind.JsonNode;

@JsonInclude(JsonInclude.Include.NON_EMPTY)
public record AnalysisData(String incidentId,
                           List<String> symptoms,
                           List<Evidence> evidence,
                           String title,
                           InitialHypothesis initialHypothesis,
                           List<Source> sources,
                           String mockCase) {
    public AnalysisData(String incidentId, List<String> symptoms, List<Evidence> evidence) {
        this(incidentId, symptoms, evidence, null, null, List.of(), null);
    }

    public AnalysisData {
        if (incidentId != null) Evidence.requireText(incidentId, "incidentId");
        symptoms = symptoms == null ? List.of() : List.copyOf(symptoms);
        symptoms.forEach(value -> Evidence.requireText(value, "symptom"));
        evidence = evidence == null ? List.of() : List.copyOf(evidence);
        var ids = new HashSet<String>();
        for (Evidence item : evidence) {
            if (!ids.add(item.id())) throw new IllegalArgumentException("Evidence IDs must be unique");
        }
        if (title != null) Evidence.requireText(title, "title");
        if (mockCase != null && !List.of("hidden_cause", "initial_confirmed", "insufficient_data").contains(mockCase)) {
            throw new IllegalArgumentException("Invalid mockCase");
        }
        sources = sources == null ? List.of() : List.copyOf(sources);
        var sourceIds = new HashSet<String>();
        for (Source source : sources) {
            if (!sourceIds.add(source.id())) throw new IllegalArgumentException("Source IDs must be unique");
            for (var record : source.records()) {
                if (!ids.add(record.get("id").textValue())) throw new IllegalArgumentException("Evidence IDs must be unique across all sources");
            }
        }
    }

    public record InitialHypothesis(String title, String description) {
        public InitialHypothesis {
            Evidence.requireText(title, "initialHypothesis.title");
            if (description != null) Evidence.requireText(description, "initialHypothesis.description");
        }
    }

    public record Source(String id, String name, String description, List<Map<String, JsonNode>> records) {
        public Source {
            Evidence.requireText(id, "source.id");
            if (name != null) Evidence.requireText(name, "source.name");
            if (description != null) Evidence.requireText(description, "source.description");
            records = List.copyOf(records);
            for (var record : records) {
                requireString(record, "id");
                requireString(record, "timestamp");
                OffsetDateTime.parse(record.get("timestamp").textValue());
                if (record.containsKey("entityId") && !record.get("entityId").isNull()) requireString(record, "entityId");
                if (record.values().stream().anyMatch(value -> !value.isValueNode()
                        || (value.isNumber() && !Double.isFinite(value.doubleValue())))) {
                    throw new IllegalArgumentException("Source record columns must be finite scalar JSON values");
                }
            }
            records = records.stream().map(Map::copyOf).toList();
        }

        private static void requireString(Map<String, JsonNode> record, String key) {
            JsonNode value = record.get(key);
            if (value == null || !value.isTextual()) throw new IllegalArgumentException(key + " must be a string");
            Evidence.requireText(value.textValue(), key);
        }
    }
}
