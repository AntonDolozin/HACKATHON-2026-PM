import copy
import json
from pathlib import Path
import unittest

from analytics_service.models import AnalysisRequest
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings
from analytics_service.adapters import ImportFailure, normalize_import
from analytics_service.models import ImportRequest

ROOT = Path(__file__).resolve().parents[3]


class FinanceTest(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "contracts/examples/request-vip-churn.json").read_text(encoding="utf-8"))
        self.service = ScriptService(Settings(_env_file=None, mode="live"))

    def run_operation(self, operation, payload=None):
        return self.service.run(operation, AnalysisRequest.model_validate(payload or self.payload).data)

    def test_computed_statistics_count_actual_records_and_sort_timeline(self):
        result = self.run_operation(Operation.STATISTICS)
        self.assertEqual(15, result.data_quality.input_count)
        self.assertEqual([8, 3, 2, 1, 1], [source.record_count for source in result.sources])
        self.assertEqual(15, len(result.timeline))
        self.assertEqual(sorted(t.timestamp for t in result.timeline), [t.timestamp for t in result.timeline])
        linked = next(o for o in result.observations if o.metric == "matched_clients")
        self.assertEqual(3, linked.value)
        self.assertIsNone(linked.baseline)
        self.assertEqual("live", result.meta.mode)

    def test_finance_diagnosis_uses_real_sources_and_initial_hypothesis(self):
        result = self.run_operation(Operation.PREDICTION)
        self.assertEqual("completed", result.status)
        self.assertIn("Gateway", result.root_cause)
        self.assertEqual(self.payload["data"]["initialHypothesis"]["title"], result.hypotheses[0].title)
        self.assertIn("CR-001", result.hypotheses[0].contradicting_evidence_ids)
        self.assertEqual(3, len(result.evidence_chain))
        self.assertIsNone(result.confidence)
        self.assertIn("TX-008", " ".join(result.uncertainty))

    def test_removing_notifications_changes_result_and_no_fixture_is_returned(self):
        self.payload["data"]["sources"] = [s for s in self.payload["data"]["sources"] if s["id"] != "push_log"]
        result = self.run_operation(Operation.PREDICTION)
        self.assertEqual("insufficient_data", result.status)
        self.assertIsNone(result.root_cause)
        self.assertEqual([], result.evidence_chain)
        self.assertEqual(12, self.run_operation(Operation.STATISTICS).data_quality.input_count)

    def test_notification_after_closure_or_without_entity_never_matches(self):
        for change in ("late", "no-entity"):
            payload = copy.deepcopy(self.payload)
            for row in payload["data"]["sources"][1]["records"]:
                if change == "late":
                    row["timestamp"] = "2026-11-15T12:00:00Z"
                else:
                    del row["entityId"]
            self.assertEqual("insufficient_data", self.run_operation(Operation.PREDICTION, payload).status)

    def test_two_competitor_chains_can_support_the_initial_explanation(self):
        self.payload["data"]["sources"] = [
            {"id": "bank", "records": [
                {"id": "C1", "timestamp": "2026-11-12T10:00:00Z", "entityId": "A", "type": "account_closed"},
                {"id": "C2", "timestamp": "2026-11-12T11:00:00Z", "entityId": "B", "type": "account_closed"}]},
            {"id": "rates", "records": [{"id": "R1", "timestamp": "2026-11-10T00:00:00Z", "previousRatePct": 2, "ratePct": 4}]},
            {"id": "crm", "records": [
                {"id": "T1", "timestamp": "2026-11-11T10:00:00Z", "entityId": "A", "topic": "better_rate_elsewhere"},
                {"id": "T2", "timestamp": "2026-11-11T11:00:00Z", "entityId": "B", "topic": "better_rate_elsewhere"}]},
        ]
        result = self.run_operation(Operation.PREDICTION)
        self.assertEqual("completed", result.status)
        self.assertEqual(self.payload["data"]["initialHypothesis"]["title"], result.root_cause)
        self.assertEqual(2, len(result.evidence_chain))
        self.assertTrue(all("rate increase" in step.statement for step in result.evidence_chain))

    def test_unknown_initial_hypothesis_is_retained_without_fabricated_support(self):
        self.payload["data"]["initialHypothesis"]["title"] = "A new account closure fee"
        result = self.run_operation(Operation.PREDICTION)
        hypothesis = result.hypotheses[0]
        self.assertEqual("A new account closure fee", hypothesis.title)
        self.assertEqual([], hypothesis.supporting_evidence_ids)

    def test_all_python_source_files_compile(self):
        for directory in (ROOT / "services/python-analytics/scripts", ROOT / "services/python-analytics/analytics_service"):
            for path in directory.rglob("*.py"):
                with self.subTest(path=path.name):
                    compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_json_import_limits_include_source_records(self):
        request = ImportRequest(format="json", content=json.dumps(self.payload))
        with self.assertRaises(ImportFailure):
            normalize_import(request, max_rows=14)
