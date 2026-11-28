from enum import Enum

from .models import AnalysisData, DiagnosisResult, StatisticsResult


class Operation(Enum):
    STATISTICS = "statistics"
    PREDICTION = "prediction"


class ScriptService:
    """Typed boundary for future calculations; HTTP input cannot select executable paths."""

    def run(self, operation: Operation, data: AnalysisData) -> StatisticsResult | DiagnosisResult:
        # TODO: connect the two fixed script entry points and enforce execution limits.
        raise NotImplementedError("Script execution is not implemented.")
