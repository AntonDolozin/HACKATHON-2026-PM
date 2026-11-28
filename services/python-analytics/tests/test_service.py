import unittest
from unittest.mock import patch

from analytics_service.models import AnalysisData, DiagnosisResult, Evidence, StatisticsResult
from analytics_service.models.results import Observation
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings

LIVE = Settings(_env_file=None, mode="live")


DATA = AnalysisData(
    incident_id="INC-TEST",
    symptoms=[],
    evidence=[Evidence(id="E1", source="log", timestamp="2026-11-28T12:00:00Z",
                       observation="retries increased")],
)
OBSERVATIONS = [Observation(id="O1", description="Retries increased", evidence_ids=["E1"])]
STATISTICS = StatisticsResult(
    incident_id="INC-TEST",
    observations=OBSERVATIONS,
    data_quality={"inputCount": 1, "missingFields": [], "duplicateIds": []},
    timeline=[],
)
DIAGNOSIS = DiagnosisResult(
    incident_id="INC-TEST",
    status="insufficient_data",
    root_cause=None,
    hypotheses=[],
    explanation="Synthetic result for the dispatch test.",
)


class ScriptServiceTest(unittest.TestCase):
    def test_statistics_operation_uses_only_the_fixed_statistics_entry_point(self):
        with patch("analytics_service.service.statistics.run", return_value=STATISTICS) as statistics_run, \
                patch("analytics_service.service.prediction.run") as prediction_run:
            result = ScriptService(LIVE).run(Operation.STATISTICS, DATA)

        self.assertEqual(STATISTICS, result)
        statistics_run.assert_called_once_with(DATA)
        prediction_run.assert_not_called()

    def test_prediction_receives_available_statistical_observations(self):
        with patch("analytics_service.service.statistics.run", return_value=STATISTICS), \
                patch("analytics_service.service.prediction.run", return_value=DIAGNOSIS) as prediction_run:
            result = ScriptService(LIVE).run(Operation.PREDICTION, DATA)

        self.assertIs(DIAGNOSIS, result)
        self.assertEqual(OBSERVATIONS, prediction_run.call_args.kwargs["observations"])

    def test_prediction_falls_back_when_statistics_is_still_a_stub(self):
        with patch("analytics_service.service.statistics.run", side_effect=NotImplementedError), \
                patch("analytics_service.service.prediction.run", return_value=DIAGNOSIS) as prediction_run:
            result = ScriptService(LIVE).run(Operation.PREDICTION, DATA)

        self.assertIs(DIAGNOSIS, result)
        self.assertIsNone(prediction_run.call_args.kwargs.get("observations"))

    def test_statistics_failure_does_not_hide_the_diagnosis(self):
        with patch("analytics_service.service.statistics.run", side_effect=RuntimeError("boom")), \
                patch("analytics_service.service.prediction.run", return_value=DIAGNOSIS) as prediction_run, \
                self.assertLogs("analytics_service.service", level="WARNING"):
            result = ScriptService(LIVE).run(Operation.PREDICTION, DATA)

        self.assertIs(DIAGNOSIS, result)
        self.assertIsNone(prediction_run.call_args.kwargs.get("observations"))

    def test_unknown_operation_cannot_select_an_arbitrary_script(self):
        with self.assertRaises(ValueError):
            ScriptService(LIVE).run(object(), DATA)


if __name__ == "__main__":
    unittest.main()
