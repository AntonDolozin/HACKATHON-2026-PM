"""Functional tests for the evidence-based diagnosis engine.

Each scenario supplies only symptoms and raw evidence. Expected root causes are
asserted in the test, never placed inside the analyzer input.
"""
import unittest

from analytics_service.models import AnalysisData, DiagnosisResult, Evidence
from analytics_service.models.results import Hypothesis, Observation
from scripts import prediction


def evidence(evidence_id, source, timestamp, observation, component=None):
    return Evidence(id=evidence_id, source=source, timestamp=timestamp,
                    component=component, observation=observation)


def incident(symptoms, evidence_items, incident_id="INC-TEST"):
    return AnalysisData(incident_id=incident_id, symptoms=symptoms, evidence=evidence_items)


def hypothesis(result, fragment):
    matches = [item for item in result.hypotheses if fragment.lower() in item.title.lower()]
    if not matches:
        raise AssertionError(f"No hypothesis containing {fragment!r} in {[h.title for h in result.hypotheses]}")
    return matches[0]


def used_ids(result):
    return {
        evidence_id
        for item in result.hypotheses
        for evidence_id in [*item.supporting_evidence_ids, *item.contradicting_evidence_ids]
    }


class HiddenCauseTest(unittest.TestCase):
    def test_retry_configuration_is_found_across_sources(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:55:00Z",
                         "Retry limit was raised from 3 to 10 and the retry backoff setting changed"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "Request retries increased significantly"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z",
                         "API p95 response time rose to 3.2 seconds"),
                evidence("E4", "load-balancer", "2026-11-28T12:01:00Z",
                         "Request rate remained stable at 120 requests per second"),
            ],
        )

        result = prediction.run(data)

        self.assertEqual("completed", result.status)
        self.assertIsNotNone(result.root_cause)
        self.assertIn("Retry", result.root_cause)
        self.assertEqual(result.root_cause, result.hypotheses[0].title)
        chosen = hypothesis(result, "Retry")
        self.assertEqual(["E1", "E2"], chosen.supporting_evidence_ids)
        traffic = hypothesis(result, "traffic")
        self.assertIn("E4", traffic.contradicting_evidence_ids)
        self.assertLessEqual(used_ids(result), {"E1", "E2", "E3", "E4"})
        self.assertIn("not a statistically calibrated probability", result.explanation)
        prediction.validate_result(result, data)

    def test_single_source_configuration_evidence_is_insufficient(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:55:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "Request retries increased significantly"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z",
                         "p95 response time rose"),
            ],
        )
        # Both retry records come from one source in this variant.
        data = data.model_copy(update={
            "evidence": [
                data.evidence[0],
                data.evidence[1].model_copy(update={"source": "change-history"}),
                data.evidence[2],
            ]
        })

        result = prediction.run(data)

        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        self.assertIn("single source", result.explanation)


class ObviousCauseTest(unittest.TestCase):
    def test_traffic_hypothesis_is_accepted_when_evidence_supports_it(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "load-balancer", "2026-11-28T12:00:00Z",
                         "Incoming traffic increased from 100 to 400 requests per second"),
                evidence("E2", "application-log", "2026-11-28T12:02:00Z",
                         "Concurrent users doubled after the campaign"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z",
                         "p95 response time increased to 4 seconds"),
            ],
        )

        result = prediction.run(data)

        self.assertEqual("completed", result.status)
        self.assertIn("traffic", result.root_cause.lower())
        self.assertEqual(["E1", "E2"], result.hypotheses[0].supporting_evidence_ids)
        self.assertTrue(any("Configuration" in item.title or "Deployment" in item.title
                            for item in result.hypotheses[1:]))
        self.assertIn("H1", result.explanation)


class InsufficientAndContradictoryEvidenceTest(unittest.TestCase):
    def test_symptom_without_causal_evidence_is_insufficient(self):
        data = incident(
            ["High response time"],
            [evidence("E1", "metrics", "2026-11-28T12:05:00Z", "p95 response time was 3 seconds")],
        )

        result = prediction.run(data)

        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        self.assertTrue(result.hypotheses)
        self.assertTrue("No evidence item directly supports" in result.explanation
                        or "at least 2" in result.explanation)
        self.assertIn("correlation", result.explanation)

    def test_contradicting_evidence_blocks_selection(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:50:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "Retry count remained unchanged"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z",
                         "p95 response time rose"),
            ],
        )

        result = prediction.run(data)

        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        configuration = hypothesis(result, "Retry")
        self.assertEqual(["E1"], configuration.supporting_evidence_ids)
        self.assertEqual(["E2"], configuration.contradicting_evidence_ids)
        self.assertIn("Contradicting evidence", result.explanation)

    def test_cause_recorded_after_impact_is_only_correlation(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "metrics", "2026-11-28T12:05:00Z", "p95 response time rose"),
                evidence("E2", "change-history", "2026-11-28T12:10:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E3", "application-log", "2026-11-28T12:12:00Z",
                         "Request retries increased"),
            ],
        )

        result = prediction.run(data)

        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        self.assertIn("does not precede", result.explanation)

    def test_empty_input_is_insufficient_without_invented_hypotheses(self):
        result = prediction.run(incident([], []))

        self.assertEqual("insufficient_data", result.status)
        self.assertEqual([], result.hypotheses)
        self.assertIsNone(result.root_cause)
        self.assertIn("No symptoms or evidence", result.explanation)


class NoiseTest(unittest.TestCase):
    def test_unrelated_evidence_is_not_referenced(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:55:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "Request retries increased significantly"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z", "p95 response time rose"),
                evidence("E4", "operations", "2026-11-28T12:10:00Z",
                         "Nightly backup job completed successfully in 42 minutes"),
            ],
        )

        result = prediction.run(data)

        self.assertEqual("completed", result.status)
        self.assertNotIn("E4", used_ids(result))
        self.assertLessEqual(used_ids(result), {"E1", "E2", "E3"})
        self.assertIn("E3", result.explanation)


class EvidenceReferenceValidationTest(unittest.TestCase):
    def setUp(self):
        self.data = incident(
            ["High response time"],
            [evidence("E1", "application-log", "2026-11-28T12:00:00Z", "retries increased"),
             evidence("E2", "metrics", "2026-11-28T12:05:00Z", "p95 response time rose")],
        )

    def test_unknown_evidence_reference_is_rejected(self):
        result = DiagnosisResult(
            incident_id="INC-TEST",
            status="completed",
            root_cause="Retry configuration change",
            hypotheses=[Hypothesis(id="H1", title="Retry configuration change",
                                   supporting_evidence_ids=["E1", "E404"],
                                   contradicting_evidence_ids=[],
                                   missing_information=[])],
            explanation="Synthetic invalid result for validation.",
        )
        with self.assertRaises(ValueError) as raised:
            prediction.validate_result(result, self.data)
        self.assertIn("E404", str(raised.exception))

    def test_completed_result_requires_matching_root_cause(self):
        result = DiagnosisResult(
            incident_id="INC-TEST",
            status="completed",
            root_cause=None,
            hypotheses=[Hypothesis(id="H1", title="Retry configuration change",
                                   supporting_evidence_ids=["E1"],
                                   contradicting_evidence_ids=[],
                                   missing_information=[])],
            explanation="Synthetic invalid result for validation.",
        )
        with self.assertRaises(ValueError):
            prediction.validate_result(result, self.data)

    def test_result_cannot_reference_evidence_from_another_incident(self):
        result = DiagnosisResult(
            incident_id="INC-OTHER",
            status="insufficient_data",
            root_cause=None,
            hypotheses=[],
            explanation="Synthetic invalid result for validation.",
        )
        with self.assertRaises(ValueError):
            prediction.validate_result(result, self.data)


class StatisticalObservationIntegrationTest(unittest.TestCase):
    def test_observation_can_link_neutral_evidence(self):
        data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:55:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "The configured value was 10 instead of 3 after the maintenance window"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z", "p95 response time rose"),
            ],
        )
        observations = [Observation(id="O1", description="The retry setting increased",
                                    evidence_ids=["E2"])]

        baseline = prediction.run(data)
        result = prediction.run(data, observations=observations)

        self.assertEqual("insufficient_data", baseline.status)
        self.assertEqual("completed", result.status)
        self.assertIn("Retry", result.root_cause)
        self.assertIn("E2", result.hypotheses[0].supporting_evidence_ids)
        self.assertIn("O1", result.explanation)


class AiReviewHookTest(unittest.TestCase):
    """The fake reviewer is a test substitute, not an AI integration."""

    def setUp(self):
        self.data = incident(
            ["High response time"],
            [
                evidence("E1", "change-history", "2026-11-28T11:55:00Z",
                         "Retry limit was raised from 3 to 10"),
                evidence("E2", "application-log", "2026-11-28T12:00:00Z",
                         "The configured value was 10 instead of 3 after the maintenance window"),
                evidence("E3", "metrics", "2026-11-28T12:05:00Z", "p95 response time rose"),
            ],
        )

    def test_valid_external_links_are_merged_and_invented_ids_ignored(self):
        def fake_reviewer(data, keys):
            self.assertIn("configuration", keys)
            return {"configuration": {
                "supportingEvidenceIds": ["E2", "E404"],
                "missingInformation": ["A rollback test"],
            }}

        with self.assertLogs("scripts.prediction", level="WARNING") as logs:
            result = prediction.run(self.data, ai_review=fake_reviewer)

        self.assertEqual("completed", result.status)
        self.assertIn("E2", result.hypotheses[0].supporting_evidence_ids)
        self.assertNotIn("E404", used_ids(result))
        self.assertTrue(any("E404" in line for line in logs.output))
        self.assertIn("external review", result.explanation)

    def test_failing_external_review_falls_back_to_deterministic_result(self):
        def failing_reviewer(data, keys):
            raise TimeoutError("provider unavailable")

        with self.assertLogs("scripts.prediction", level="WARNING"):
            result = prediction.run(self.data, ai_review=failing_reviewer)

        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)


if __name__ == "__main__":
    unittest.main()
