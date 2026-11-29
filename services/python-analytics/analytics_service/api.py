"""HTTP transport, normalization and shared error responses; no calculations or persistence."""
import json
import logging
from http import HTTPStatus
from time import perf_counter
from pydantic import ValidationError

from .build_info import BUILD, CONTRACT_VERSION
from .adapters import ImportFailure, normalize_import
from .correlation import HEADER, normalize_request_id, request_id_context
from .dataset_catalog import DatasetError, DatasetNotFound, build_request, discover
from .errors import error_payload, validation_details
from .models import AnalysisRequest, DatasetSelection, DiagnosisResult, StatisticsResult
from .models.ingestion import ImportRequest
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
    config = settings if settings is not None else get_settings()
    service = script_service if script_service is not None else ScriptService(config)

    def application(environ, start_response):
        request_id = normalize_request_id(environ.get("HTTP_X_REQUEST_ID"))
        token = request_id_context.set(request_id)
        started = perf_counter()
        path = environ.get("PATH_INFO", "/")
        method = environ.get("REQUEST_METHOD", "GET")

        def reply(status, payload, extra_headers=()):
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            start_response(f"{status.value} {status.phrase}", [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))), (HEADER, request_id), *extra_headers,
            ])
            logger.info("method=%s path=%r status=%s durationMs=%.1f", method, path, status.value,
                        (perf_counter() - started) * 1000)
            return [body]

        def fail(status, code, message, details=None, extra_headers=()):
            return reply(status, error_payload(code, message, details), extra_headers)

        def handle():
            if path == "/health":
                if method != "GET":
                    return fail(HTTPStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED", "HTTP method is not supported.", extra_headers=[("Allow", "GET")])
                return reply(HTTPStatus.OK, {"status": "ok", "service": "python-analytics", "mode": config.mode, "llm": config.llm_provider, "contractVersion": CONTRACT_VERSION, "build": BUILD,
                    "mlEnabled": config.ml_enabled})
            if path not in ROUTES and path not in ("/v1/imports", "/v1/datasets", "/v1/datasets/request"):
                return fail(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Endpoint not found.")
            if path == "/v1/datasets":
                if method != "GET":
                    return fail(HTTPStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED",
                                "HTTP method is not supported.", extra_headers=[("Allow", "GET")])
                return reply(HTTPStatus.OK, {"datasets": [
                    item.payload() for item in discover(config.datasets_dir)]})
            if method != "POST":
                return fail(HTTPStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED", "HTTP method is not supported.", extra_headers=[("Allow", "POST")])
            if environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower() != "application/json":
                return fail(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "JSON_REQUIRED", "Content-Type must be application/json.")
            try:
                length = int(environ.get("CONTENT_LENGTH") or "0")
            except ValueError:
                return fail(HTTPStatus.BAD_REQUEST, "INVALID_LENGTH", "Invalid Content-Length.")
            if length < 0:
                return fail(HTTPStatus.BAD_REQUEST, "INVALID_LENGTH", "Invalid Content-Length.")
            if length > config.max_body_bytes:
                return fail(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "PAYLOAD_TOO_LARGE", "Request body exceeds the size limit.")
            raw = environ["wsgi.input"].read(length)
            if len(raw) != length:
                return fail(HTTPStatus.BAD_REQUEST, "INVALID_LENGTH", "Request body length does not match Content-Length.")
            try:
                payload = json.loads(raw, parse_constant=_reject_constant)
            except (ValueError, UnicodeError):
                return fail(HTTPStatus.BAD_REQUEST, "INVALID_JSON", "Malformed JSON request.")
            if path == "/v1/datasets/request":
                try:
                    selection = DatasetSelection.model_validate(payload)
                except ValidationError as error:
                    return fail(HTTPStatus.BAD_REQUEST, "INVALID_DATA", "Request does not match the contract.", validation_details(error))
                try:
                    normalized = build_request(selection.dataset, selection.limit,
                                               selection.target, selection.incident_id,
                                               config.datasets_dir, config.max_body_bytes,
                                               selection.target_kind)
                except DatasetNotFound as error:
                    return fail(HTTPStatus.NOT_FOUND, "DATASET_NOT_FOUND", str(error))
                except DatasetError as error:
                    return fail(HTTPStatus.BAD_REQUEST, "INVALID_DATASET", str(error))
                return reply(HTTPStatus.OK, normalized)
            try:
                model = ImportRequest if path == "/v1/imports" else AnalysisRequest
                request = model.model_validate(payload)
            except ValidationError as error:
                return fail(HTTPStatus.BAD_REQUEST, "INVALID_DATA", "Request does not match the contract.", validation_details(error))
            if path == "/v1/imports":
                try:
                    normalized = normalize_import(request, config.max_import_rows)
                except ImportFailure as error:
                    return fail(HTTPStatus.BAD_REQUEST, "INVALID_IMPORT", str(error), error.details)
                return reply(HTTPStatus.OK, normalized.model_dump(mode="json", by_alias=True, exclude_none=True))
            operation, result_model = ROUTES[path]
            try:
                result = result_model.model_validate(service.run(operation, request.data))
            except NotImplementedError:
                return fail(HTTPStatus.NOT_IMPLEMENTED, "NOT_IMPLEMENTED", "Calculations and Python script execution are not implemented yet.")
            except Exception:
                logger.exception("Analysis failed: operation=%s incidentId=%s", operation.value, request.data.incident_id)
                return fail(HTTPStatus.INTERNAL_SERVER_ERROR, "ANALYSIS_FAILED", "Analysis failed.")
            return reply(HTTPStatus.OK, result.model_dump(mode="json", by_alias=True))

        try:
            return handle()
        except Exception:
            logger.exception("Unhandled request failure")
            return fail(HTTPStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "An internal error occurred.")
        finally:
            request_id_context.reset(token)

    return application


application = create_application()
