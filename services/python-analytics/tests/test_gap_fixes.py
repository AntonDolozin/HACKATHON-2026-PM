import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from analytics_service.api import create_application
from analytics_service.build_info import load_build
from analytics_service.models import AnalysisRequest, StatisticsResult
from analytics_service.service import ScriptService, Operation
from analytics_service.settings import Settings
from scripts import prediction

ROOT = Path(__file__).resolve().parents[3]
LIVE = Settings(_env_file=None, mode="live", ml_enabled=False, llm_provider="stub")

class GapFixTest(unittest.TestCase):
    def sample(self):
        return AnalysisRequest.model_validate_json((ROOT / "contracts/examples/request-vip-churn.json").read_text(encoding="utf-8")).data

    def test_health_advertises_the_contract_and_artifact_build(self):
        captured = []
        raw = b"".join(create_application(settings=LIVE)({"PATH_INFO":"/health", "REQUEST_METHOD":"GET"}, lambda status, headers: captured.append(status)))
        result = json.loads(raw)
        self.assertEqual("200 OK", captured[0])
        self.assertEqual("0.1", result["contractVersion"])
        self.assertEqual("0.1.0", result["build"]["version"])
        self.assertEqual({"version", "commit", "sourceState"}, set(result["build"]))
        self.assertFalse(result["mlEnabled"])

    def test_build_metadata_validates_values_and_ignores_extra_fields(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "build.json"
            for value in [[], {"commit":"invalid", "sourceState":"wrong"}]:
                path.write_text(json.dumps(value), encoding="utf-8")
                self.assertEqual("unknown", load_build(path)["commit"])
            path.write_text(json.dumps({"commit":"a" * 40, "sourceState":"dirty", "secret":"omitted"}), encoding="utf-8")
            self.assertEqual({"version":"0.1.0", "commit":"a" * 40, "sourceState":"dirty"}, load_build(path))

    def test_finance_prediction_skips_unused_statistics(self):
        with patch("analytics_service.service.statistics.run") as calculate:
            result = ScriptService(LIVE).run(Operation.PREDICTION, self.sample())
        self.assertEqual("completed", result.status)
        calculate.assert_not_called()

    def test_non_finance_sources_use_generic_engine_and_original_ids(self):
        data = AnalysisRequest.model_validate_json((ROOT / "data/benchmark/cases/case-024.json").read_text(encoding="utf-8")).data
        self.assertFalse(prediction.is_finance_input(data))
        result = ScriptService(LIVE).run(Operation.PREDICTION, data)
        self.assertEqual("Retry configuration change", result.root_cause)
        self.assertEqual("live", result.meta.mode)
        known = {record.id for source in data.sources for record in source.records}
        self.assertTrue(result.evidence_chain)
        self.assertTrue(all(set(step.evidence_ids) <= known for step in result.evidence_chain))

    def test_cache_reuses_only_identical_inputs_and_protects_the_cached_model(self):
        data = self.sample(); service = ScriptService(LIVE)
        result = StatisticsResult(incident_id=data.incident_id, data_quality={"inputCount":15})
        with patch("analytics_service.service.statistics.run", return_value=result) as calculate:
            first = service.run(Operation.STATISTICS, data)
            first.data_quality.input_count = 999
            second = service.run(Operation.STATISTICS, data)
            self.assertEqual(15, second.data_quality.input_count)
            self.assertEqual(1, calculate.call_count)
            service.run(Operation.STATISTICS, data.model_copy(update={"symptoms":["New information"]}))
            self.assertEqual(2, calculate.call_count)

    def test_cache_expires_and_is_bounded(self):
        data = self.sample(); service = ScriptService(LIVE)
        def calculate(item): return StatisticsResult(incident_id=item.incident_id, data_quality={"inputCount":0})
        with patch("analytics_service.service.statistics.run", side_effect=calculate), patch("analytics_service.service.monotonic", return_value=10):
            service.run(Operation.STATISTICS, data)
        with patch("analytics_service.service.statistics.run", side_effect=calculate) as run, patch("analytics_service.service.monotonic", return_value=71):
            service.run(Operation.STATISTICS, data)
            run.assert_called_once()
            for i in range(40): service.run(Operation.STATISTICS, data.model_copy(update={"incident_id":f"OTHER-{i}"}))
        self.assertEqual(32, len(service._statistics_cache))

    def test_optional_ml_failure_preserves_the_selected_cause(self):
        data = self.sample(); baseline = prediction.run(data, use_ml=False, use_llm=False)
        with patch("scripts.ml_model.available", return_value=True), patch("scripts.ml_model.confidence_for_result", side_effect=RuntimeError("unavailable")), self.assertLogs("scripts.prediction", level="WARNING"):
            result = prediction.run(data, use_ml=True, use_llm=False)
        self.assertEqual(baseline.root_cause, result.root_cause)
        self.assertEqual(baseline.hypotheses, result.hypotheses)

    def test_benchmark_metrics_count_false_positives_and_abstentions(self):
        spec = importlib.util.spec_from_file_location("evaluate_diagnosis", ROOT / "scripts/evaluate_diagnosis.py")
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        rows = [dict(expectedLabel="gateway", predictedLabel="rates", exactRootCorrect=False, top1Correct=False, initialIsCorrect=False, hasInitial=True, selectedInitial=True), dict(expectedLabel="insufficient_data", predictedLabel="insufficient_data", exactRootCorrect=True, top1Correct=False, initialIsCorrect=False, hasInitial=True, selectedInitial=False)]
        result = module.metrics(rows)
        self.assertEqual(0.5, result["exactRootCauseAccuracy"])
        self.assertEqual(0.5, result["initialHypothesisFalsePositiveRate"])
        self.assertEqual(1, result["insufficientPrecision"])
        self.assertEqual(0, result["top1HypothesisAccuracy"])
