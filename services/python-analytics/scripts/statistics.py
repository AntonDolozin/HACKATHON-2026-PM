"""Reserved statistics entry point; the shared contract is defined in contracts/."""
from analytics_service.models import AnalysisData, StatisticsResult


def run(data: AnalysisData) -> StatisticsResult:
    raise NotImplementedError("Statistics calculation is not implemented.")
