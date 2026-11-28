import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from analytics_service.models import AnalysisRequest, DiagnosisResult, StatisticsResult, ApiError, ImportRequest
from analytics_service.settings import Settings

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
MODELS = {"analysis-request": AnalysisRequest, "statistics-result": StatisticsResult,
          "diagnosis-result": DiagnosisResult, "import-request": ImportRequest, "api-error": ApiError}


class SettingsAndContractsTest(unittest.TestCase):
    def test_shared_examples_and_exported_schemas_match_models(self):
        for name, model in MODELS.items():
            with self.subTest(name=name):
                payload = json.loads((CONTRACTS / "examples" / f"{name}.json").read_text(encoding="utf-8"))
                model.model_validate(payload)
                schema = json.loads((CONTRACTS / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
                schema.pop("$schema")
                self.assertEqual(model.model_json_schema(by_alias=True), schema)

    def test_finance_examples_follow_the_same_models(self):
        prefixes = (("analysis-request", AnalysisRequest), ("request-", AnalysisRequest),
                    ("statistics-", StatisticsResult), ("diagnosis-", DiagnosisResult),
                    ("import-", ImportRequest), ("api-", ApiError))
        for path in (CONTRACTS / "examples").glob("*.json"):
            model = next(model for prefix, model in prefixes if path.name.startswith(prefix))
            with self.subTest(example=path.name):
                model.model_validate_json(path.read_text(encoding="utf-8"))

    def test_environment_overrides_dotenv(self):
        with TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("ANALYTICS_PORT=9001\nANALYTICS_LOG_LEVEL=WARNING\n", encoding="utf-8")
            with patch.dict(os.environ, {"ANALYTICS_PORT": "9002"}, clear=True):
                settings = Settings(_env_file=env_file)
            self.assertEqual(9002, settings.port)
            self.assertEqual("WARNING", settings.log_level)

    def test_invalid_settings_fail_at_startup(self):
        for values in ({"port": 0}, {"port": 65536}, {"max_body_bytes": 0}, {"log_level": "INVALID"},
                       {"mode": "invalid"}, {"LLM_PROVIDER": "unconfigured"}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                Settings(_env_file=None, **values)
