import io
import json
import unittest
from analytics_service.api import MAX_BODY_BYTES, create_application
from analytics_service.service import Operation


class ApiTest(unittest.TestCase):
    def request(self, path, body=b'{"data":{}}', method="POST", service=None, **overrides):
        environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
                   "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
                   "wsgi.input": io.BytesIO(body)}
        environ.update(overrides)
        response = {}
        def start_response(status, headers):
            response["status"] = int(status.split()[0])
        payload = b"".join(create_application(service)(environ, start_response))
        return response["status"], json.loads(payload)

    def test_health(self):
        status, body = self.request("/health", method="GET")
        self.assertEqual(200, status)
        self.assertEqual("skeleton", body["mode"])

    def test_both_operations_are_explicit_stubs(self):
        for path in ("/v1/statistics", "/v1/predictions"):
            with self.subTest(path=path):
                self.assertEqual((501, "NOT_IMPLEMENTED"),
                                 (lambda r: (r[0], r[1]["code"]))(self.request(path)))

    def test_routes_select_fixed_operations(self):
        class CaptureService:
            def run(self, operation, data):
                self.operation, self.data = operation, data
                return {"result": None}
        service = CaptureService()
        for path, operation in (("/v1/statistics", Operation.STATISTICS),
                                ("/v1/predictions", Operation.PREDICTION)):
            status, _ = self.request(path, b'{"data":{"sample":1}}', service=service)
            self.assertEqual(200, status)
            self.assertEqual(operation, service.operation)
            self.assertEqual({"sample": 1}, service.data)

    def test_invalid_input(self):
        for body in (b"invalid", b"[]", b"{}", b'{"data":null}', b'{"data":NaN}'):
            with self.subTest(body=body):
                self.assertEqual(400, self.request("/v1/statistics", body)[0])

    def test_http_boundaries(self):
        self.assertEqual(404, self.request("/scripts/arbitrary.py")[0])
        self.assertEqual(405, self.request("/v1/statistics", method="GET")[0])
        self.assertEqual(415, self.request("/v1/statistics", CONTENT_TYPE="text/plain")[0])
        self.assertEqual(413, self.request("/v1/statistics", CONTENT_LENGTH=str(MAX_BODY_BYTES + 1))[0])


if __name__ == "__main__":
    unittest.main()
