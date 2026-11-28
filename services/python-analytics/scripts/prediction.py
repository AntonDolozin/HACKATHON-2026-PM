"""Reserved diagnosis entry point. No model, training or inference is included."""
from analytics_service.models import AnalysisData, DiagnosisResult


def run(data: AnalysisData) -> DiagnosisResult:
    raise NotImplementedError("Prediction model is not implemented.")
