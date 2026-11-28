package com.hackathon.app;

import com.hackathon.app.analytics.AnalysisRequest;
import com.hackathon.app.analytics.model.AnalysisData;
import com.hackathon.app.analytics.model.DiagnosisResult;
import com.hackathon.app.analytics.model.Evidence;
import com.hackathon.app.analytics.model.StatisticsResult;
import com.hackathon.app.service.AnalysisResultValidator;
import com.hackathon.app.service.InvalidAnalyticsResultException;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class AnalysisResultValidatorTest {
    private final AnalysisResultValidator validator = new AnalysisResultValidator();
    private final AnalysisRequest request = new AnalysisRequest(new AnalysisData(
            "INC-1",
            List.of("High response time"),
            List.of(new Evidence("E1", "application-log", Instant.parse("2026-11-28T12:00:00Z"),
                    "api", "Request retries increased"))));

    @Test
    void acceptsAValidCompletedDiagnosis() {
        DiagnosisResult result = new DiagnosisResult("INC-1", DiagnosisResult.Status.COMPLETED,
                "Retry configuration change",
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change",
                        List.of("E1"), List.of(), List.of("Change history"))),
                "Supported by E1.");

        assertDoesNotThrow(() -> validator.validate(request, result));
    }

    @Test
    void rejectsUnknownEvidenceReferences() {
        DiagnosisResult result = diagnosis("INC-1", DiagnosisResult.Status.COMPLETED,
                "Retry configuration change", List.of("E404"), List.of(), "Retry configuration change");

        InvalidAnalyticsResultException error =
                assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
        org.junit.jupiter.api.Assertions.assertTrue(error.getMessage().contains("E404"));
    }

    @Test
    void rejectsCompletedDiagnosisWithoutMatchingRootCause() {
        DiagnosisResult noRootCause = diagnosis("INC-1", DiagnosisResult.Status.COMPLETED,
                null, List.of("E1"), List.of(), "Retry configuration change");
        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, noRootCause));

        DiagnosisResult wrongRootCause = diagnosis("INC-1", DiagnosisResult.Status.COMPLETED,
                "Traffic growth", List.of("E1"), List.of(), "Retry configuration change");
        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, wrongRootCause));
    }

    @Test
    void rejectsRootCauseForInsufficientData() {
        DiagnosisResult result = diagnosis("INC-1", DiagnosisResult.Status.INSUFFICIENT_DATA,
                "Traffic growth", List.of("E1"), List.of(), "Only correlation is available.");

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    @Test
    void rejectsEvidenceListedAsBothSupportAndContradiction() {
        DiagnosisResult result = diagnosis("INC-1", DiagnosisResult.Status.INSUFFICIENT_DATA,
                null, List.of("E1"), List.of("E1"), "Conflicting evidence.");

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    @Test
    void rejectsResultForAnotherIncident() {
        DiagnosisResult result = diagnosis("INC-2", DiagnosisResult.Status.INSUFFICIENT_DATA,
                null, List.of(), List.of(), "No evidence.");

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    @Test
    void rejectsStatisticsThatReferenceUnknownEvidence() {
        StatisticsResult result = new StatisticsResult("INC-1",
                List.of(new StatisticsResult.Observation("O1", "Retries increased", List.of("E404"))),
                new StatisticsResult.DataQuality(1, List.of(), List.of()),
                List.of());

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    private static DiagnosisResult diagnosis(String incidentId, DiagnosisResult.Status status, String rootCause,
                                             List<String> supporting, List<String> contradicting, String title) {
        return new DiagnosisResult(incidentId, status, rootCause,
                List.of(new DiagnosisResult.Hypothesis("H1", title, supporting, contradicting, List.of())),
                "Synthetic result for validator tests.");
    }
}
