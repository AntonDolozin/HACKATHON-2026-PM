"""Rule-engine title specializations must retain their ML feature family."""
import unittest

from analytics_service.models import AnalysisData
from scripts import ml_model, prediction


class MlRoutingTest(unittest.TestCase):
    def test_specialized_configuration_winners_keep_their_feature_family(self):
        for change, followup in (
            ("Retry limit was raised from 3 to 10", "Request retries increased significantly"),
            ("A new release was deployed", "The deployment introduced a configuration change"),
        ):
            with self.subTest(change=change):
                data = AnalysisData.model_validate({"symptoms": ["High response time"], "evidence": [
                    {"id": "E1", "source": "change-history", "timestamp": "2026-11-28T11:55:00Z", "observation": change},
                    {"id": "E2", "source": "application-log", "timestamp": "2026-11-28T12:00:00Z", "observation": followup},
                    {"id": "E3", "source": "metrics", "timestamp": "2026-11-28T12:05:00Z", "observation": "p95 response time rose to 3.2 seconds"},
                ]})
                result = prediction.run(data, use_ml=False, use_llm=False)
                self.assertEqual("completed", result.status)
                self.assertEqual("configuration", ml_model.family_of(result.root_cause))
                winner_index = next(index for index, hypothesis in enumerate(result.hypotheses)
                                    if hypothesis.id == result.root_cause_hypothesis_id)
                rows = ml_model.case_rows(result, data)
                feature = ml_model.feature_names().index("family_configuration")
                self.assertEqual(1, rows[winner_index][feature])

    def test_unknown_and_finance_titles_do_not_gain_a_generic_ml_family(self):
        for title in ("Unrecognized cause", "A competitor raised savings rates",
                      "Gateway disruption and declined-payment notifications preceded account closures"):
            with self.subTest(title=title):
                self.assertIsNone(ml_model.family_of(title))


if __name__ == "__main__":
    unittest.main()
