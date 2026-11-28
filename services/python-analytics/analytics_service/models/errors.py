from typing import Annotated
from pydantic import Field, StringConstraints
from .base import ContractModel, NonBlank


class ErrorDetail(ContractModel):
    field: NonBlank
    message: NonBlank


class ApiError(ContractModel):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]
    message: NonBlank
    details: list[ErrorDetail]
    request_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
