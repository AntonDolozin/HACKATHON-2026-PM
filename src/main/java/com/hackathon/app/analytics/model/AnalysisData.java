package com.hackathon.app.analytics.model;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.util.List;
import java.util.HashSet;

@JsonInclude(JsonInclude.Include.NON_EMPTY)
public record AnalysisData(String incidentId,
                           List<String> symptoms,
                           List<Evidence> evidence) {
    public AnalysisData {
        if (incidentId != null) Evidence.requireText(incidentId, "incidentId");
        symptoms = symptoms == null ? List.of() : List.copyOf(symptoms);
        symptoms.forEach(value -> Evidence.requireText(value, "symptom"));
        evidence = evidence == null ? List.of() : List.copyOf(evidence);
        var ids = new HashSet<String>();
        for (Evidence item : evidence) {
            if (!ids.add(item.id())) throw new IllegalArgumentException("Evidence IDs must be unique");
        }
    }
}
