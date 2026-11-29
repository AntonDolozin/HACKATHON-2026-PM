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


def labelled_data():
    """Thirty records whose only signal lives in text columns, not numbers."""
    categories = ["groceries", "travel", "utilities"]
    return AnalysisData.model_validate({"incidentId": "LABELS", "sources": [{
        "id": "ledger", "records": [
            {"id": f"L{index}", "timestamp": f"2026-11-28T12:{index:02d}:00Z",
             "category": categories[index % 3],
             "channel": "card" if index % 3 else "cash",
             "amount": float(index + 1) * (10 if index % 3 == 0 else 1)}
            for index in range(30)]}]})


class CategoricalCorrelationTest(unittest.TestCase):
    def test_text_columns_are_measured_instead_of_dropped(self):
        observations = calculate_correlation(labelled_data())
        metrics = {item.metric for item in observations}
        self.assertIn("category~channel", metrics)
        self.assertIn("category~amount", metrics)

    def test_category_pair_uses_cramers_v_and_category_number_uses_eta(self):
        observations = {item.metric: item for item in calculate_correlation(labelled_data())}
        pair = observations["category~channel"]
        self.assertIn("(V=", pair.description)
        # This synthetic table encodes the category in the amount, so the
        # correlation ratio must see it while a linear coefficient would not.
        spread = observations["category~amount"]
        self.assertIn("(eta=", spread.description)
        self.assertGreater(spread.strength, 0.3)

    def test_identifier_and_free_text_columns_are_not_profiled(self):
        data = labelled_data()
        metrics = {item.metric for item in calculate_correlation(data)}
        self.assertFalse(any("timestamp" in metric for metric in metrics))
