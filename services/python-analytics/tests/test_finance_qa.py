"""Michaela/Olexi's repeatable finance QA matrix; not an accuracy benchmark."""
import copy
import json
from pathlib import Path
import unittest

from analytics_service.models import AnalysisRequest
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings

ROOT = Path(__file__).resolve().parents[3]


class FinanceQATest(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "contracts/examples/request-vip-churn.json").read_text(encoding="utf-8"))
        self.live = ScriptService(Settings(_env_file=None, mode="live"))

    def run_prediction(self, payload=None, service=None):
        return (service or self.live).run(Operation.PREDICTION,
            AnalysisRequest.model_validate(payload or self.payload).data)

    def test_unrelated_noise_preserves_the_three_client_chains(self):
        self.payload["data"]["sources"].append({"id": "unrelated_news", "records": [
            {"id": "NOISE-1", "timestamp": "2026-11-09T12:00:00Z",
             "topic": "office_refurbishment", "text": "The bank repainted a meeting room."}]})
        result = self.run_prediction()
        self.assertEqual("completed", result.status)
        self.assertEqual(3, len(result.evidence_chain))
        self.assertNotIn("NOISE-1", [ref for step in result.evidence_chain for ref in step.evidence_ids])

    def test_missing_notifications_never_receive_the_original_answer(self):
        self.payload["data"]["sources"] = [s for s in self.payload["data"]["sources"] if s["id"] != "push_log"]
        result = self.run_prediction()
        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        self.assertEqual([], result.evidence_chain)

    def test_late_competitor_change_is_counter_evidence_not_a_cause(self):
        result = self.run_prediction()
        first = result.hypotheses[0]
        self.assertEqual(self.payload["data"]["initialHypothesis"]["title"], first.title)
        self.assertIn("CR-001", first.contradicting_evidence_ids)
        self.assertEqual("completed", result.status)
        self.assertIn("Gateway", result.root_cause)

    def test_mock_and_live_are_explicit_and_different(self):
        mock = ScriptService(Settings(_env_file=None, mode="mock"))
        for case, status in [("hidden_cause", "root_cause_found"),
                             ("initial_confirmed", "initial_hypothesis_confirmed"),
                             ("insufficient_data", "insufficient_data")]:
            payload = copy.deepcopy(self.payload)
            payload["data"]["mockCase"] = case
            with self.subTest(case=case):
                result = self.run_prediction(payload, mock)
                self.assertEqual(status, result.status)
                self.assertEqual("mock", result.meta.mode)
        live_result = self.run_prediction()
        self.assertEqual("live", live_result.meta.mode)
        self.assertEqual("completed", live_result.status)

    def test_every_chain_reference_resolves_to_the_supplied_input(self):
        result = self.run_prediction()
        ids = {record["id"] for source in self.payload["data"]["sources"] for record in source["records"]}
        for step in result.evidence_chain:
            self.assertTrue(step.evidence_ids)
            self.assertTrue(set(step.evidence_ids) <= ids)


if __name__ == "__main__":
    unittest.main()
