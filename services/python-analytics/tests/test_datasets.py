import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from analytics_service.api import create_application
from analytics_service.dataset_catalog import (
    DatasetError,
    DatasetNotFound,
    build_request,
    discover,
)
from analytics_service.models import AnalysisRequest
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings


def write_claims(path: Path, rows: int = 60) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["claim_id", "submitted", "region", "amount", "is_fraud"])
        for index in range(rows):
            fraud = 1 if index % 3 == 0 else 0
            writer.writerow([
                f"C-{index:03d}",
                f"2026-01-{(index % 28) + 1:02d}",
                "east" if index % 2 else "west",
                (500 + index * 7) if fraud else (20 + index),
                fraud,
            ])


def write_anomalies(path: Path, rows: int = 40) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["reading_id", "value", "note"])
        for index in range(rows):
            value = 900 if index == 7 else 10 + (index % 3)
            writer.writerow([f"R-{index:03d}", value, "nominal"])


class DatasetTestCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        write_claims(self.root / "claims.csv")
        write_anomalies(self.root / "anomalies.csv")
        (self.root / "european_debt.parquet").write_bytes(b"PAR1-not-really")

    def tearDown(self):
        self.directory.cleanup()

    def settings(self, **overrides):
        return Settings(_env_file=None, mode="live", datasets_dir=self.root, **overrides)

    def request(self, path, body=b"{}", method="POST", config=None):
        environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
                   "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
                   "wsgi.input": io.BytesIO(body)}
        response = {}

        def start_response(status, headers):
            response["status"] = int(status.split()[0])

        payload = b"".join(create_application(None, config or self.settings())(environ, start_response))
        return response["status"], json.loads(payload)

    def test_catalog_lists_csv_files_and_explains_unsupported_parquet(self):
        items = {item.id: item for item in discover(self.root)}
        self.assertEqual({"claims", "anomalies", "european_debt"}, set(items))
        self.assertTrue(items["claims"].supported)
        self.assertEqual(60, items["claims"].rows)
        self.assertEqual(["claim_id", "submitted", "region", "amount", "is_fraud"],
                         items["claims"].columns)
        self.assertFalse(items["european_debt"].supported)
        self.assertIn("parquet", items["european_debt"].reason.lower())

    def test_build_request_samples_deterministically_and_records_provenance(self):
        first = build_request("claims", limit=25, root=self.root)
        second = build_request("claims", limit=25, root=self.root)
        self.assertEqual(first, second)
        data = AnalysisRequest.model_validate(first).data
        self.assertEqual(1, len(data.sources))
        source = data.sources[0]
        self.assertTrue(source.description.startswith("dataset:claims;rows=25/60;"))
        self.assertIn("target=is_fraud", source.description)
        self.assertIn("timestamp=submitted", source.description)
        self.assertEqual(25, len(source.records))
        record = source.records[0]
        original_index = int(record.model_extra['claim_id'].split('-')[1])
        self.assertEqual(f"2026-01-{(original_index % 28) + 1:02d}T00:00:00Z",
                         record.timestamp.isoformat().replace("+00:00", "Z"))
        self.assertNotIn("submitted", record.model_extra)

    def test_explicit_target_and_bad_inputs_are_rejected(self):
        payload = build_request("claims", limit=40, target="region", root=self.root)
        self.assertIn("target=region", payload["data"]["sources"][0]["description"])
        with self.assertRaises(DatasetError):
            build_request("claims", target="missing", root=self.root)
        with self.assertRaises(DatasetError):
            build_request("european_debt", root=self.root)
        with self.assertRaises(DatasetNotFound):
            build_request("../claims", root=self.root)

    def test_http_catalog_and_request_endpoints(self):
        status, body = self.request("/v1/datasets", method="GET")
        self.assertEqual(200, status)
        self.assertEqual(3, len(body["datasets"]))
        self.assertTrue(any(item["id"] == "claims" and item["supported"] for item in body["datasets"]))

        status, body = self.request("/v1/datasets/request",
                                    json.dumps({"dataset": "claims", "limit": 30}).encode())
        self.assertEqual(200, status)
        self.assertEqual(30, len(body["data"]["sources"][0]["records"]))

        status, body = self.request("/v1/datasets/request",
                                    json.dumps({"dataset": "absent"}).encode())
        self.assertEqual(404, status)
        self.assertEqual("DATASET_NOT_FOUND", body["code"])

        status, body = self.request("/v1/datasets/request",
                                    json.dumps({"dataset": "european_debt"}).encode())
        self.assertEqual(400, status)
        self.assertEqual("INVALID_DATASET", body["code"])

        status, _ = self.request("/v1/datasets", method="POST")
        self.assertEqual(405, status)

    def test_dataset_diagnosis_reports_a_measured_association(self):
        service = ScriptService(self.settings())
        data = AnalysisRequest.model_validate(build_request("claims", limit=60, root=self.root)).data
        statistics = service.run(Operation.STATISTICS, data)
        diagnosis = service.run(Operation.PREDICTION, data)
        self.assertEqual("completed", diagnosis.status)
        self.assertIn("amount", diagnosis.root_cause.lower())
        self.assertIsNone(diagnosis.confidence)
        self.assertIn('permutation p=', diagnosis.hypotheses[0].rationale)
        self.assertGreater(diagnosis.hypotheses[0].score, .3)
        self.assertIn("not proof of causation", diagnosis.explanation)
        self.assertTrue(diagnosis.evidence_chain)
        known = {record.id for source in data.sources for record in source.records}
        referenced = {ref for hypothesis in diagnosis.hypotheses
                      for ref in (*hypothesis.supporting_evidence_ids,
                                  *hypothesis.contradicting_evidence_ids)}
        self.assertLessEqual(referenced, known)
        self.assertTrue(statistics.observations)

    def test_too_few_unique_rows_keep_anomalies_as_statistics_not_hypotheses(self):
        data = AnalysisRequest.model_validate(
            build_request("anomalies", limit=40, root=self.root)).data
        service = ScriptService(self.settings())
        statistics = service.run(Operation.STATISTICS, data)
        diagnosis = service.run(Operation.PREDICTION, data)
        self.assertEqual("insufficient_data", diagnosis.status)
        self.assertIsNone(diagnosis.root_cause)
        self.assertFalse(diagnosis.hypotheses)
        self.assertTrue(any(item.kind == 'anomaly' for item in statistics.observations))
        self.assertIn("Outcome value is present", diagnosis.explanation)
        self.assertIn("fewer than 5", diagnosis.explanation)

    def test_empty_catalog_directory_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as empty:
            status, body = self.request("/v1/datasets", method="GET",
                                        config=Settings(_env_file=None, mode="live",
                                                        datasets_dir=Path(empty)))
        self.assertEqual((200, {"datasets": []}), (status, body))


if __name__ == "__main__":
    unittest.main()
