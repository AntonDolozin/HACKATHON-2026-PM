"""WSGI transport with validated request and result contracts."""
import json
import logging
from http import HTTPStatus

from pydantic import ValidationError

from .models import AnalysisRequest, DiagnosisResult, StatisticsResult
from .service import Operation, ScriptService
from .settings import get_settings

logger = logging.getLogger(__name__)
ROUTES = {
    "/v1/statistics": (Operation.STATISTICS, StatisticsResult),
    "/v1/predictions": (Operation.PREDICTION, DiagnosisResult),
}


def _reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")


def create_application(script_service=None, settings=None):
    service = script_service if script_service is not None else ScriptService()
    config = settings if settings is not None else get_settings()

    def application(environ, start_response):
        def reply(status, payload, extra_headers=()):
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            start_response(f"{status.value} {status.phrase}", [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))), *extra_headers,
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
        if length > config.max_body_bytes:
            return reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"code": "PAYLOAD_TOO_LARGE"})
        raw = environ["wsgi.input"].read(length)
        if len(raw) != length:
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_LENGTH"})
        try:
            payload = json.loads(raw, parse_constant=_reject_constant)
        except (ValueError, UnicodeError):
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_JSON"})
        try:
            request = AnalysisRequest.model_validate(payload)
        except ValidationError:
            return reply(HTTPStatus.BAD_REQUEST, {"code": "INVALID_DATA", "message": "Request does not match the analysis contract"})
        operation, result_model = ROUTES[path]
        try:
            result = result_model.model_validate(service.run(operation, request.data))
        except NotImplementedError:
            return reply(HTTPStatus.NOT_IMPLEMENTED, {
                "code": "NOT_IMPLEMENTED",
                "message": "Statistics, prediction and script execution are not implemented.",
            })
        except Exception:
            logger.exception("Analysis failed: operation=%s incidentId=%s", operation.value, request.data.incident_id)
            return reply(HTTPStatus.INTERNAL_SERVER_ERROR, {"code": "ANALYSIS_FAILED"})
        return reply(HTTPStatus.OK, result.model_dump(mode="json", by_alias=True))

    return application


application = create_application()
