from enum import Enum
from typing import Any


class Operation(Enum):
    STATISTICS = "statistics"
    PREDICTION = "prediction"


class ScriptService:
    """Future script invocation boundary. Callers cannot supply executable paths."""

    def run(self, operation: Operation, data: dict[str, Any]) -> dict[str, Any]:
        # TODO: map operations to fixed scripts, define schemas and execution limits.
        raise NotImplementedError("Script execution is not implemented.")
