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
                    "api", "Request retries increased")),
            null, null, List.of(), null));

    @Test
    void acceptsAValidCompletedDiagnosis() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.COMPLETED,
                "Retry configuration change",
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", false, "confirmed",
                        null, null, null, List.of("E1"), List.of(), List.of("Change history"))),
                "Supported by E1.", "H1", null, List.of(), List.of(), null);

        assertDoesNotThrow(() -> validator.validate(request, result));
    }

    @Test
    void acceptsRootCauseFoundStatusWithAReportedWinner() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.ROOT_CAUSE_FOUND,
                "Retry configuration change",
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", true, "confirmed",
                        0.8, "E1 is the earliest cause", null, List.of("E1"), List.of(), List.of())),
                "Supported by E1.", "H1", 0.8, List.of(), List.of(), null);

        assertDoesNotThrow(() -> validator.validate(request, result));
    }

    @Test
    void acceptsRootCauseHypothesisIdWithoutRootCauseText() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.ROOT_CAUSE_FOUND,
                null,
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", false, "confirmed",
                        null, null, null, List.of("E1"), List.of(), List.of())),
                "Supported by E1.", "H1", null, List.of(), List.of(), null);

        assertDoesNotThrow(() -> validator.validate(request, result));
    }

    @Test
    void rejectsRootCauseTextThatDisagreesWithTheHypothesisId() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.ROOT_CAUSE_FOUND,
                "Traffic growth",
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", false, "confirmed",
                        null, null, null, List.of("E1"), List.of(), List.of())),
                "Supported by E1.", "H1", null, List.of(), List.of(), null);

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    @Test
    void rejectsInsufficientDataThatStillNamesARootCauseHypothesis() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.INSUFFICIENT_DATA,
                null,
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", false, "open",
                        null, null, null, List.of("E1"), List.of(), List.of())),
                "Only correlation is available.", "H1", null, List.of(), List.of(), null);

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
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
    void rejectsUnknownRootCauseHypothesisId() {
        DiagnosisResult result = new DiagnosisResult(null, "INC-1", DiagnosisResult.Status.COMPLETED,
                "Retry configuration change",
                List.of(new DiagnosisResult.Hypothesis("H1", "Retry configuration change", false, "confirmed",
                        null, null, null, List.of("E1"), List.of(), List.of())),
                "Supported by E1.", "H9", null, List.of(), List.of(), null);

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
        StatisticsResult result = new StatisticsResult(null, "INC-1",
                List.of(new StatisticsResult.Observation("O1", "Retries increased", null, null, null,
                        null, null, null, List.of("E404"))),
                new StatisticsResult.DataQuality(1, List.of(), List.of(), List.of()),
                List.of(), List.of(), null);

        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validate(request, result));
    }

    @Test
    void rejectsExplicitlyIncompatibleContractsAndKeepsLegacyResponsesCompatible() {
        assertDoesNotThrow(() -> validator.validateContractVersion("0.1"));
        assertDoesNotThrow(() -> validator.validateContractVersion(null));
        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validateContractVersion("9.9"));
        assertThrows(InvalidAnalyticsResultException.class, () -> validator.validateContractVersion(""));
    }

    private static DiagnosisResult diagnosis(String incidentId, DiagnosisResult.Status status, String rootCause,
                                             List<String> supporting, List<String> contradicting, String title) {
        return new DiagnosisResult(null, incidentId, status, rootCause,
                List.of(new DiagnosisResult.Hypothesis("H1", title, false, "open", null, null, null,
                        supporting, contradicting, List.of())),
                "Synthetic result for validator tests.", null, null, List.of(), List.of(), null);
    }
}
