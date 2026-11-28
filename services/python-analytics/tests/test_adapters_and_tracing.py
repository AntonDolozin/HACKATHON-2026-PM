from concurrent.futures import ThreadPoolExecutor
import io
import json
import logging
from pathlib import Path
import unittest
from uuid import UUID

from analytics_service.adapters import ImportFailure, normalize_import
from analytics_service.api import create_application
from analytics_service.correlation import RequestIdLogFilter, current_request_id
from analytics_service.models import ApiError, ImportRequest
from analytics_service.settings import Settings

ROOT = Path(__file__).resolve().parents[3]
LIVE = Settings(_env_file=None, mode="live")


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def invoke(path, payload=None, request_id=None, method="POST", settings=None, **overrides):
    raw = json.dumps(payload if payload is not None else {"data": {}}).encode()
    environ = {"PATH_INFO": path, "REQUEST_METHOD": method, "CONTENT_TYPE": "application/json",
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)}
    if request_id is not None:
        environ["HTTP_X_REQUEST_ID"] = request_id
    environ.update(overrides)
    response = {}
    def start_response(status, headers):
        response["status"] = int(status.split()[0])
        response["headers"] = dict(headers)
    body = b"".join(create_application(settings=settings or Settings(_env_file=None, mode="live"))(environ, start_response))
    return response["status"], json.loads(body), response["headers"]


class AdapterAndScenarioTest(unittest.TestCase):
    def test_csv_and_json_preserve_the_same_evidence(self):
        expected = load("data/samples/normal.json")
        csv_request = ImportRequest(format="csv", content=(ROOT / "data/samples/normal.csv").read_text(), incident_id="INC-DEMO-001")
        json_request = ImportRequest(format="json", content=json.dumps(expected))
        csv_result = normalize_import(csv_request)
        json_result = normalize_import(json_request)
        self.assertEqual(csv_result.data.evidence, json_result.data.evidence)
        self.assertEqual("INC-DEMO-001", csv_result.data.incident_id)
        self.assertEqual(expected["data"]["evidence"][0]["observation"], csv_result.data.evidence[0].observation)

    def test_bad_csv_and_conflicting_incident_ids_are_rejected(self):
        bodies = ["id,timestamp\nE1,now", "id,id,source,timestamp,observation\n1,2,a,b,c",
                  "id,source,timestamp,observation\nE1,log,bad-time,notice",
                  'id,source,timestamp,observation\nE1,log,"unterminated,notice']
        for content in bodies:
            with self.subTest(content=content), self.assertRaises(ImportFailure):
                normalize_import(ImportRequest(format="csv", content=content))
        with self.assertRaises(ImportFailure):
            normalize_import(ImportRequest(format="json", content=json.dumps(load("data/samples/normal.json")), incident_id="OTHER"))

    def test_row_limits_apply_to_both_formats(self):
        for format, filename in [("csv", "normal.csv"), ("json", "normal.json")]:
            request = ImportRequest(format=format, content=(ROOT / "data/samples" / filename).read_text())
            with self.subTest(format=format), self.assertRaises(ImportFailure):
                normalize_import(request, max_rows=1)

    def test_import_route_returns_data_without_running_analysis(self):
        request = load("contracts/examples/import-request.json")
        status, result, headers = invoke("/v1/imports", request, "import-test-001")
        self.assertEqual(200, status)
        self.assertEqual(["E1", "E2"], [item["id"] for item in result["data"]["evidence"]])
        self.assertEqual("import-test-001", headers["X-Request-Id"])
        self.assertNotIn("rootCause", result)

    def test_scenarios_use_separate_expected_answers(self):
        for name in ("normal", "empty", "contradictory"):
            payload = load(f"data/samples/{name}.json")
            expected = load(f"data/expected/{name}.json")
            self.assertNotIn("futureEvaluation", payload)
            status, _, _ = invoke("/v1/statistics", payload, settings=LIVE)
            self.assertEqual(expected["analysisHttpStatus"], status)
            status, normalized, _ = invoke("/v1/imports", {"format": "json", "content": json.dumps(payload)})
            self.assertEqual(expected["importHttpStatus"], status)
            self.assertEqual(expected["evidenceIds"], [item["id"] for item in normalized["data"]["evidence"]])
            self.assertNotIn("futureEvaluation", normalized)


class ErrorAndTracingTest(unittest.TestCase):
    def test_error_shapes_and_ids_are_consistent(self):
        cases = [
            ("/missing", {}, {}, 404),
            ("/v1/statistics", {}, {"method": "GET"}, 405),
            ("/v1/statistics", {}, {"CONTENT_TYPE": "text/plain"}, 415),
            ("/v1/statistics", {"data": None}, {}, 400),
            ("/v1/statistics", {}, {"settings": Settings(_env_file=None, max_body_bytes=1)}, 413),
            ("/v1/imports", {"format": "csv", "content": "wrong-header"}, {}, 400),
        ]
        for path, payload, options, expected_status in cases:
            with self.subTest(path=path, expected=expected_status):
                status, body, headers = invoke(path, payload, "trace-common-001", **options)
                self.assertEqual(expected_status, status)
                ApiError.model_validate(body)
                self.assertEqual({"code", "message", "details", "requestId"}, set(body))
                self.assertEqual("trace-common-001", body["requestId"])
                self.assertEqual(body["requestId"], headers["X-Request-Id"])

    def test_missing_or_invalid_ids_generate_uuids(self):
        for incoming in (None, "bad id", "x" * 65, "bad\nheader"):
            for path, expected_status in (("/v1/statistics", 200), ("/missing", 404)):
                with self.subTest(incoming=incoming, path=path):
                    status, body, headers = invoke(path, request_id=incoming, settings=LIVE)
                    self.assertEqual(expected_status, status)
                    UUID(headers["X-Request-Id"])
                    if expected_status == 200:
                        self.assertNotIn("requestId", body)
                    else:
                        UUID(body["requestId"])
                        self.assertEqual(body["requestId"], headers["X-Request-Id"])
                    self.assertEqual("-", current_request_id())

    def test_parallel_requests_do_not_leak_ids(self):
        ids = [f"parallel-{index}" for index in range(8)]
        def run(request_id):
            success, success_body, success_headers = invoke("/v1/statistics", request_id=request_id, settings=LIVE)
            error, error_body, error_headers = invoke("/missing", request_id=request_id, settings=LIVE)
            self.assertNotIn("requestId", success_body)
            self.assertEqual("-", current_request_id())
            return success, success_headers["X-Request-Id"], error, error_body["requestId"], error_headers["X-Request-Id"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(run, ids))
        self.assertEqual([(200, value, 404, value, value) for value in ids], results)
        self.assertEqual("-", current_request_id())

    def test_runtime_logging_filter_uses_the_active_request_id(self):
        records = []
        class Capture(logging.Handler):
            def emit(self, record):
                records.append(record)
        handler = Capture()
        handler.addFilter(RequestIdLogFilter())
        logger = logging.getLogger("analytics_service.api")
        old_level = logger.level
        logger.setLevel(logging.INFO)
        logger.addHandler(handler)
        try:
            invoke("/v1/statistics", request_id="log-test-001")
        finally:
            logger.removeHandler(handler)
            logger.setLevel(old_level)
        self.assertTrue(records)
        self.assertTrue(all(record.request_id == "log-test-001" for record in records))
        self.assertEqual("-", current_request_id())
