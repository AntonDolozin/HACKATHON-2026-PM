"""Minimal WSGI transport; no external Python packages are needed."""
import json
from http import HTTPStatus
from .service import Operation, ScriptService

MAX_BODY_BYTES = 1_048_576
ROUTES = {
    "/v1/statistics": Operation.STATISTICS,
    "/v1/predictions": Operation.PREDICTION,
}


def _reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def create_application(script_service=None):
    service = script_service if script_service is not None else ScriptService()

    def application(environ, start_response):
        def reply(status, payload, extra_headers=()):
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            start_response(f"{status.value} {status.phrase}", [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                *extra_headers,
            ])
            return [body]

        path = environ.get("PATH_INFO", "/")
        method = environ.get("REQUEST_METHOD", "GET")
        if path == "/health":
            if method != "GET":
                return reply(HTTPStatus.METHOD_NOT_ALLOWED, {"code": "METHOD_NOT_ALLOWED"}, [("Allow", "GET")])
            return reply(HTTPStatus.OK, {"status": "ok", "service": "python-analytics", "mode": "skeleton"})
        if path not in ROUTES:
            return reply(HTTPStatus.NOT_FOUND, {"code": "NOT_FOUND"})
        if method != "POST":
            return reply(HTTPStatus.METHOD_NOT_ALLOWED, {"code": "METHOD_NOT_ALLOWED"}, [("Allow", "POST")])
        if environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
            return reply(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"code": "JSON_REQUIRED"})
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError:
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_LENGTH"})
        if length < 0:
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_LENGTH"})
        if length > MAX_BODY_BYTES:
            return reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"code": "PAYLOAD_TOO_LARGE"})
        try:
            payload = json.loads(environ["wsgi.input"].read(length), parse_constant=_reject_constant)
        except (ValueError, UnicodeError):
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_JSON"})
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_DATA", "message": "data must be an object"})
        try:
            result = service.run(ROUTES[path], payload["data"])
        except NotImplementedError:
            return reply(HTTPStatus.NOT_IMPLEMENTED, {
                "code": "NOT_IMPLEMENTED",
                "message": "Statistics, prediction and script execution are not implemented.",
            })
        return reply(HTTPStatus.OK, result)

    return application


application = create_application()
