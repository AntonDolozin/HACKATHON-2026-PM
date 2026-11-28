"""Export shared JSON Schemas from the Python contract models."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytics_service.models import AnalysisRequest, DiagnosisResult, StatisticsResult

root = Path(__file__).resolve().parents[3] / "contracts/schemas"
root.mkdir(parents=True, exist_ok=True)
for name, model in (("analysis-request", AnalysisRequest), ("statistics-result", StatisticsResult),
                    ("diagnosis-result", DiagnosisResult)):
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **model.model_json_schema(by_alias=True)}
    (root / f"{name}.schema.json").write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("Exported 3 JSON Schemas")
