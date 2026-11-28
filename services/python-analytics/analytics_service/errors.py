from pydantic import ValidationError
from .correlation import current_request_id
from .models.errors import ApiError


def validation_details(error: ValidationError) -> list[dict[str, str]]:
    details = []
    for item in error.errors(include_url=False, include_context=False, include_input=False)[:20]:
        field = ""
        for part in item["loc"]:
            field += f"[{part}]" if isinstance(part, int) else ("." if field else "") + str(part)
        details.append({"field": field or "body", "message": item["msg"][:300]})
    return details


def error_payload(code: str, message: str, details=None) -> dict:
    return ApiError(code=code, message=message, details=details or [],
                    request_id=current_request_id()).model_dump(by_alias=True)
