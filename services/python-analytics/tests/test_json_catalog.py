import json
import tempfile
import unittest
from pathlib import Path

from analytics_service.dataset_catalog import discover, build_request, DatasetError
from analytics_service.models import AnalysisRequest
from analytics_service.service import ScriptService, Operation
from analytics_service.settings import Settings


class JsonCatalogTest(unittest.TestCase):
    def test_finance_starters_are_real_inputs_with_distinct_computed_outcomes(self):
        root = Path(__file__).resolve().parents[3]
        path = root / "src/main/resources/static/samples/finance-scenarios.json"
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        self.assertTrue(payload["synthetic"])
        self.assertEqual(3, len(payload["scenarios"]))
        service = ScriptService(Settings(_env_file=None, mode="live"))
        results = []
        for item in payload["scenarios"]:
            data = AnalysisRequest.model_validate({"data": item["data"]}).data
            results.append(service.run(Operation.PREDICTION, data))
        self.assertEqual(["completed", "completed", "insufficient_data"], [r.status for r in results])
        self.assertIn("Gateway", results[0].root_cause)
        self.assertEqual(payload["scenarios"][1]["data"]["initialHypothesis"]["title"], results[1].root_cause)
        self.assertIsNone(results[2].root_cause)

    def test_json_and_csv_are_discoverable_and_analyzable(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rows = [{"customer_id": f"C{i}", "monthly_spend": 80 + i, "churn": i % 2} for i in range(30)]
            (root / "retention.json").write_text(json.dumps(rows), encoding="utf-8")
            (root / "retention.csv").write_text("customer_id,monthly_spend,churn\n" + "\n".join(f"C{i},{80+i},{i%2}" for i in range(30)), encoding="utf-8")
            entries = discover(root)
            self.assertEqual({"csv", "json"}, {e.format for e in entries})
            self.assertEqual(2, len({e.id for e in entries}))
            for entry in entries:
                self.assertTrue(entry.supported)
                self.assertEqual(30, entry.rows)
                payload = build_request(entry.id, limit=20, target="churn", root=root, requested_kind="categorical")
                parsed = AnalysisRequest.model_validate(payload)
                self.assertEqual(20, len(parsed.data.sources[0].records))
                self.assertIn("target=churn", parsed.data.sources[0].description)

    def test_invalid_nested_empty_and_non_finite_json_are_labelled_unsupported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, content in {"nested": '[{"a":{"secret":1}}]', "empty":"[]", "bad":"{", "nan":'[{"amount":NaN}]', "infinite":'[{"amount":1e999}]'}.items():
                (root / f"{name}.json").write_text(content, encoding="utf-8")
            for entry in discover(root):
                self.assertFalse(entry.supported)
                self.assertTrue(entry.reason)
                with self.assertRaises(DatasetError):
                    build_request(entry.id, root=root)

    def test_json_keeps_catalog_path_traversal_protection(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(DatasetError):
                build_request("../outside.json", root=Path(folder))
