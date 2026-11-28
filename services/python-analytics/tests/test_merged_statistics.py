import unittest

from analytics_service.models import AnalysisData
from scripts.statistics import calculate_correlation, run


def metric_data(count=6):
    return AnalysisData.model_validate({"incidentId": "MERGE-CHECK", "sources": [{
        "id": "metrics", "records": [
            {"id": f"M{i}", "timestamp": f"2026-11-28T12:0{i}:00Z", "latency": i + 1, "queueSize": 2 * (i + 1)}
            for i in range(count)]}]})


class MergedStatisticsTest(unittest.TestCase):
    def test_counts_timeline_and_teammate_correlations_are_returned_together(self):
        data = metric_data()
        result = run(data)
        self.assertEqual(6, result.data_quality.input_count)
        self.assertEqual(6, len(result.timeline))
        summaries = {item.metric: item for item in result.observations
                     if item.description and "population standard deviation=" in item.description}
        self.assertEqual({"latency", "queue size"}, set(summaries))
        self.assertAlmostEqual(3.5, summaries["latency"].value)
        self.assertAlmostEqual(7, summaries["queue size"].value)
        self.assertIn("median=3.500", summaries["latency"].description)
        self.assertIn("population standard deviation=1.708", summaries["latency"].description)
        self.assertEqual({f"M{i}" for i in range(6)}, set(summaries["latency"].evidence_ids))
        correlations = [item for item in result.observations if item.metric == "latency~queue size"]
        self.assertEqual(1, len(correlations))
        self.assertAlmostEqual(1, correlations[0].value)
        self.assertEqual({f"M{i}" for i in range(6)}, set(correlations[0].evidence_ids))

    def test_small_sample_keeps_counts_without_claiming_correlation(self):
        result = run(metric_data(3))
        self.assertEqual(3, result.data_quality.input_count)
        self.assertFalse(any(item.metric == "latency~queue size" for item in result.observations))

    def test_unsupported_method_still_rejected(self):
        with self.assertRaises(ValueError):
            calculate_correlation(metric_data(), method="spearman")

    def test_single_reading_does_not_claim_a_spread_summary(self):
        result = run(metric_data(1))
        self.assertEqual(1, result.data_quality.input_count)
        self.assertFalse(any(item.description and "population standard deviation=" in item.description
                             for item in result.observations))
