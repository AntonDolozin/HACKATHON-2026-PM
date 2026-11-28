import logging
from enum import Enum

from scripts import prediction, statistics

from .models import AnalysisData, DiagnosisResult, StatisticsResult

logger = logging.getLogger(__name__)


class Operation(Enum):
    STATISTICS = "statistics"
    PREDICTION = "prediction"


class ScriptService:
    """Typed boundary for the two fixed operations; HTTP input cannot select a script path."""

    def run(self, operation: Operation, data: AnalysisData) -> StatisticsResult | DiagnosisResult:
        if operation is Operation.STATISTICS:
            return statistics.run(data)
        if operation is Operation.PREDICTION:
            return prediction.run(data, observations=self._observations(data))
        raise ValueError(f"Unsupported analysis operation: {operation!r}")

    @staticmethod
    def _observations(data: AnalysisData):
        """Use Anton's statistics when available; diagnosis still works without it."""
        try:
            result = statistics.run(data)
        except NotImplementedError:
            return None
        except Exception:  # Optional enrichment must not hide the deterministic diagnosis.
            logger.warning("Statistics failed; diagnosis will run without statistical observations",
                           exc_info=True)
            return None
        return result.observations if isinstance(result, StatisticsResult) else None
