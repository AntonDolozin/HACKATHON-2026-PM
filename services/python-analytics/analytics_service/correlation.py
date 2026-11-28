from contextvars import ContextVar
import logging
import re
from uuid import uuid4

HEADER = "X-Request-Id"
REQUEST_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
request_id_context = ContextVar("request_id", default="-")


def normalize_request_id(value: str | None) -> str:
    return value if value and re.fullmatch(REQUEST_ID_PATTERN, value) else str(uuid4())


def current_request_id() -> str:
    return request_id_context.get()


class RequestIdLogFilter(logging.Filter):
    def filter(self, record):
        record.request_id = current_request_id()
        return True
