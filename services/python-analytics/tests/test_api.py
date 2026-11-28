import io
import json
from pathlib import Path
import unittest

from analytics_service.api import create_application
from analytics_service.models import AnalysisData, DiagnosisResult, StatisticsResult
from analytics_service.service import Operation
from analytics_service.settings import Settings

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts/examples"


def example(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


class ApiTest(unittest.TestCase):
    def request(self, path, body=b'{"data":{}}', method="POST", service=None, settings=None, **overrides):
        environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
                   "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
                   "wsgi.input": io.BytesIO(body)}
        environ.update(overrides)
        response = {}
        def start_response(status, headers):
            response["status"] = int(status.split()[0])
        config = settings if settings is not None else Settings(_env_file=None)
        payload = b"".join(create_application(service, config)(environ, start_response))
        return response["status"], json.loads(payload)

    def test_health(self):
        status, body = self.request("/health", method="GET")
        self.assertEqual(200, status)
        self.assertEqual("mock", body["mode"])

    def test_both_operations_are_explicit_stubs(self):
        for path in ("/v1/statistics", "/v1/predictions"):
            with self.subTest(path=path):
                status, body = self.request(path, settings=Settings(_env_file=None, mode="live"))
                self.assertEqual(501, status)
                self.assertEqual("NOT_IMPLEMENTED", body["code"])

    def test_shared_request_reaches_both_fixed_operations(self):
        class CaptureService:
            def run(self, operation, data):
                self.operation, self.data = operation, data
                if operation is Operation.STATISTICS:
                    return StatisticsResult.model_validate(example("statistics-result.json"))
                return DiagnosisResult.model_validate(example("diagnosis-result.json"))
        service = CaptureService()
        body = json.dumps(example("analysis-request.json")).encode()
        for path, operation in (("/v1/statistics", Operation.STATISTICS),
                                ("/v1/predictions", Operation.PREDICTION)):
            status, result = self.request(path, body, service=service)
            self.assertEqual(200, status)
            self.assertEqual("INC-001", result["incidentId"])
            self.assertEqual(operation, service.operation)
            self.assertIsInstance(service.data, AnalysisData)
            self.assertEqual("E1", service.data.evidence[0].id)

    def test_invalid_input_does_not_reach_service(self):
        class FailIfCalled:
            def run(self, *args):
                raise AssertionError("Invalid input reached the service")
        bodies = [b"invalid", b"[]", b"{}", b'{"data":null}', b'{"data":NaN}',
                  b'{"data":{"unknown":1}}', b'{"data":{"incidentId":" "}}']
        bad_timestamp = example("analysis-request.json")
        bad_timestamp["data"]["evidence"][0]["timestamp"] = "2026-11-28T12:00:00"
        bodies.append(json.dumps(bad_timestamp).encode())
        duplicate = example("analysis-request.json")
        duplicate["data"]["evidence"] *= 2
        bodies.append(json.dumps(duplicate).encode())
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(400, self.request("/v1/statistics", body, service=FailIfCalled())[0])

    def test_http_boundaries_and_configured_size_limit(self):
        self.assertEqual(404, self.request("/scripts/arbitrary.py")[0])
        self.assertEqual(405, self.request("/v1/statistics", method="GET")[0])
        self.assertEqual(415, self.request("/v1/statistics", CONTENT_TYPE="text/plain")[0])
        self.assertEqual(413, self.request("/v1/statistics", settings=Settings(_env_file=None, max_body_bytes=5))[0])
        self.assertEqual(400, self.request("/v1/statistics", CONTENT_LENGTH="100")[0])

    def test_invalid_result_is_an_error_not_an_unvalidated_success(self):
        class BadService:
            def run(self, *args):
                return {"unexpected": "result"}
        with self.assertLogs("analytics_service.api", level="ERROR"):
            status, body = self.request("/v1/statistics", service=BadService())
        self.assertEqual((500, "ANALYSIS_FAILED"), (status, body["code"]))


if __name__ == "__main__":
    unittest.main()
