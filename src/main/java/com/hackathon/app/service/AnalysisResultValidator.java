package com.hackathon.app.service;

import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.analytics.model.StatisticsResult;
import org.springframework.stereotype.Component;

import java.util.HashSet;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/**
 * Validates what the Python service returned before it is stored or shown.
 * Typed deserialization already rejects unknown fields; this checks semantic
 * invariants that the JSON Schema cannot express: every referenced evidence ID
 * must exist in the request, a completed diagnosis must name one of its
 * hypotheses, and an insufficient diagnosis must not invent a root cause.
 */
@Component
public class AnalysisResultValidator {

    public StatisticsResult validate(AnalysisRequest request, StatisticsResult result) {
        if (result == null) throw invalid("The analytics service returned no statistics result");
        requireMatchingIncident(request, result.incidentId());
        Set<String> known = knownEvidenceIds(request);
        if (result.dataQuality() == null) throw invalid("Statistics result is missing dataQuality");
        for (StatisticsResult.Observation observation : requireList(result.observations(), "observations")) {
            if (observation == null) throw invalid("Statistics result contains a null observation");
            requireText(observation.id(), "observation id");
            requireReferences(known, observation.evidenceIds(), "observation " + observation.id());
        }
        for (StatisticsResult.TimelineEntry entry : requireList(result.timeline(), "timeline")) {
            if (entry == null) throw invalid("Statistics result contains a null timeline entry");
            if (entry.timestamp() == null) throw invalid("Timeline entry is missing a timestamp");
            requireReferences(known, entry.evidenceIds(), "timeline entry");
        }
        return result;
    }

    public DiagnosisResult validate(AnalysisRequest request, DiagnosisResult result) {
        if (result == null) throw invalid("The analytics service returned no diagnosis result");
        requireMatchingIncident(request, result.incidentId());
        if (result.status() == null) throw invalid("Diagnosis result is missing status");
        requireText(result.explanation(), "explanation");
        Set<String> known = knownEvidenceIds(request);
        Set<String> ids = new HashSet<>();
        Set<String> titles = new HashSet<>();
        for (DiagnosisResult.Hypothesis hypothesis : requireList(result.hypotheses(), "hypotheses")) {
            if (hypothesis == null) throw invalid("Diagnosis result contains a null hypothesis");
            requireText(hypothesis.id(), "hypothesis id");
            requireText(hypothesis.title(), "hypothesis title");
            if (!ids.add(hypothesis.id())) {
                throw invalid("Diagnosis result contains duplicate hypothesis ID " + hypothesis.id());
            }
            titles.add(hypothesis.title());
            Set<String> supporting = requireReferences(
                    known, hypothesis.supportingEvidenceIds(), "hypothesis " + hypothesis.id());
            Set<String> contradicting = requireReferences(
                    known, hypothesis.contradictingEvidenceIds(), "hypothesis " + hypothesis.id());
            Set<String> overlap = new HashSet<>(supporting);
            overlap.retainAll(contradicting);
            if (!overlap.isEmpty()) {
                throw invalid("Hypothesis " + hypothesis.id()
                        + " lists the same evidence as support and contradiction: " + overlap);
            }
            requireList(hypothesis.missingInformation(), "missingInformation");
        }
        if (result.status() == DiagnosisResult.Status.COMPLETED) {
            requireText(result.rootCause(), "rootCause");
            if (!titles.contains(result.rootCause())) {
                throw invalid("rootCause must name one of the reported hypotheses");
            }
        } else if (result.rootCause() != null) {
            throw invalid("An insufficient_data diagnosis must not report a rootCause");
        }
        return result;
    }

    private static Set<String> knownEvidenceIds(AnalysisRequest request) {
        Set<String> ids = new HashSet<>();
        for (Evidence evidence : requireList(request.data().evidence(), "evidence")) {
            if (evidence == null) throw invalid("Request contains null evidence");
            ids.add(evidence.id());
        }
        return ids;
    }

    private static void requireMatchingIncident(AnalysisRequest request, String resultIncidentId) {
        if (!Objects.equals(request.data().incidentId(), resultIncidentId)) {
            throw invalid("The result incidentId does not match the analysed incident");
        }
    }

    private static Set<String> requireReferences(Set<String> known, List<String> references, String where) {
        List<String> values = requireList(references, where + " evidence IDs");
        Set<String> result = new HashSet<>();
        for (String reference : values) {
            requireText(reference, where + " evidence ID");
            if (!known.contains(reference)) {
                throw invalid(where + " references unknown evidence ID " + reference);
            }
            result.add(reference);
        }
        return result;
    }

    private static <T> List<T> requireList(List<T> value, String name) {
        if (value == null) throw invalid("Result is missing " + name);
        return value;
    }

    private static void requireText(String value, String field) {
        if (value == null || value.isBlank()) throw invalid(field + " must not be blank");
    }

    private static InvalidAnalyticsResultException invalid(String message) {
        return new InvalidAnalyticsResultException(message);
    }
}
