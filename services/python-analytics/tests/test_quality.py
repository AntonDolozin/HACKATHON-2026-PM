import unittest

from analytics_service.models import AnalysisData
from scripts.statistics import run


def request(records):
    return AnalysisData.model_validate({"sources": [{"id": "payments", "records": records}]})


class QualityTest(unittest.TestCase):
    def test_distinct_ids_with_identical_content_are_reported_without_deletion(self):
        first = {"id": "P1", "timestamp": "2026-11-28T12:00:00Z", "amount": 10}
        result = run(request([first, {**first, "id": "P2"}]))
        self.assertEqual(["P2"], result.data_quality.duplicate_ids)
        self.assertEqual(1, result.sources[0].duplicate_count)
        self.assertEqual(2, result.data_quality.input_count)
        self.assertEqual(2, len(result.timeline))

    def test_similar_values_at_distinct_times_are_not_duplicates(self):
        result = run(request([{"id": f"P{i}", "timestamp": f"2026-11-28T12:0{i}:00Z", "amount": 10} for i in range(3)]))
        self.assertEqual([], result.data_quality.duplicate_ids)

    def test_clear_numeric_outlier_is_cited_and_original_value_retained(self):
        records = [{"id": f"P{i}", "timestamp": f"2026-11-28T12:0{i}:00Z", "amount": value}
                   for i, value in enumerate([9, 10, 10, 11, 1000])]
        data = request(records)
        result = run(data)
        flagged = [item for item in result.observations if item.kind == "anomaly"]
        self.assertEqual(1, len(flagged))
        self.assertEqual(["P4"], flagged[0].evidence_ids)
        self.assertEqual(1000, flagged[0].value)
        self.assertEqual(10, flagged[0].baseline)
        self.assertEqual(1000, data.sources[0].records[-1].model_extra["amount"])

    def test_constant_sample_flags_only_deviation_and_small_sample_is_not_scored(self):
        records = [{"id": f"P{i}", "timestamp": f"2026-11-28T12:0{i}:00Z", "amount": value}
                   for i, value in enumerate([10, 10, 10, 10, 1000])]
        self.assertEqual(1, sum(item.kind == "anomaly" for item in run(request(records)).observations))
        self.assertFalse(any(item.kind == "anomaly" for item in run(request(records[-3:])).observations))
