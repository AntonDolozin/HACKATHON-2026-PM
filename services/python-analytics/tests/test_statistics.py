import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analytics_service.models import AnalysisData
from scripts.statistics import calculate_correlation, read_dataset, run


class ReadDatasetTimestampTest(unittest.TestCase):
    def test_empty_and_invalid_timestamps_remain_missing(self):
        rows = ["timestamp,value", ",0", "not-a-date,1"]
        rows.extend(
            f"2026-11-28T12:{index - 2:02}:00Z,{index}"
            for index in range(2, 50)
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "timestamps.csv"
            path.write_text("\n".join(rows), encoding="utf-8")
            data, report = read_dataset(path, winsorise=False, return_report=True)

        self.assertEqual(50, len(data))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(data["timestamp"]))
        self.assertEqual(2, int(data["timestamp"].isna().sum()))
        self.assertEqual(1, report["values_coerced_to_missing"]["timestamp"])
        self.assertNotIn("timestamp", report["imputed"])


class StatisticsRunTest(unittest.TestCase):
    def test_run_returns_unique_observations_and_reports_imputation(self):
        data = AnalysisData.model_validate(
            {
                "incidentId": "INC-RUN",
                "sources": [
                    {
                        "id": "metrics",
                        "name": "Metrics",
                        "records": [
                            {"id": "R1", "timestamp": "2026-11-28T12:00:00Z", "latencyMs": 100, "sampleTimestamp": "2026-11-28T11:59:00Z"},
                            {"id": "R2", "timestamp": "2026-11-28T12:01:00Z", "latencyMs": None, "sampleTimestamp": "bad-time"},
                            {"id": "R3", "timestamp": "2026-11-28T12:02:00Z", "latencyMs": 300, "sampleTimestamp": "2026-11-28T12:01:00Z"},
                        ],
                    }
                ],
            }
        )

        result = run(data)

        self.assertEqual("0.1", result.contract_version)
        self.assertEqual("INC-RUN", result.incident_id)
        self.assertEqual(
            ["temporal_order", "data_quality", None],
            [observation.kind for observation in result.observations],
        )
        self.assertEqual(
            len(result.observations),
            len({observation.id for observation in result.observations}),
        )
        self.assertEqual(
            ["metrics.latencyMs", "metrics.sampleTimestamp"],
            result.data_quality.missing_fields,
        )
        self.assertEqual(3, result.data_quality.input_count)
        self.assertAlmostEqual(1 / 3, result.sources[0].missing_rate)
        self.assertIn("Imputed", result.data_quality.issues[0].description)
        self.assertIsNone(data.sources[0].records[1].model_extra["latencyMs"])

    def test_run_groups_anomaly_before_temporal_and_summary_observations(self):
        records = [
            {
                "id": f"R{index}",
                "timestamp": f"2026-11-28T12:{index - 1:02}:00Z",
                "entityId": "C-1",
                "responseTimeMs": value,
            }
            for index, value in enumerate([10, 10, 10, 11, 10, 100], start=1)
        ]
        data = AnalysisData.model_validate(
            {"incidentId": "INC-ANOMALY", "sources": [{"id": "metrics", "records": records}]}
        )

        result = run(data)

        self.assertEqual(
            ["anomaly", "temporal_order", None],
            [observation.kind for observation in result.observations],
        )
        anomaly = result.observations[0]
        self.assertEqual("response time ms", anomaly.metric)
        self.assertEqual(100, anomaly.value)
        self.assertEqual(10, anomaly.baseline)
        self.assertEqual(["R6"], anomaly.evidence_ids)
        change = result.observations[1]
        self.assertEqual(["R1", "R6"], change.evidence_ids)
        self.assertEqual(
            len(result.observations),
            len({observation.id for observation in result.observations}),
        )

    def test_run_returns_valid_result_for_empty_analysis(self):
        result = run(AnalysisData(incident_id="INC-EMPTY"))

        self.assertEqual("INC-EMPTY", result.incident_id)
        self.assertEqual([], result.observations)
        self.assertEqual(0, result.data_quality.input_count)
        self.assertIsNotNone(result.meta)


class CorrelationObservationTest(unittest.TestCase):
    def test_evidence_mentions_become_cited_correlations(self):
        data = AnalysisData.model_validate(
            {
                "evidence": [
                    {
                        "id": f"E{index}",
                        "source": "monitoring",
                        "component": "api",
                        "timestamp": f"2026-11-28T12:0{index}:00Z",
                        "observation": (
                            f"latency was {200 + index * 50} ms and "
                            f"error rate was {1 + index * 0.5}%"
                        ),
                    }
                    for index in range(6)
                ]
            }
        )

        observations = calculate_correlation(data)

        self.assertEqual(1, len(observations))
        observation = observations[0]
        self.assertEqual("latency ms~error rate %", observation.metric)
        self.assertAlmostEqual(1.0, observation.value)
        self.assertIsNone(observation.kind)
        self.assertIn("not causation", observation.description)
        self.assertEqual(
            [f"E{index}" for index in range(6)], observation.evidence_ids
        )

    def test_prose_without_numbered_metrics_is_not_correlated(self):
        data = AnalysisData.model_validate(
            {
                "evidence": [
                    {
                        "id": f"E{index}",
                        "source": "crm",
                        "timestamp": f"2026-11-28T12:0{index}:00Z",
                        "observation": "Customer complained about a declined payment.",
                    }
                    for index in range(6)
                ]
            }
        )

        self.assertEqual([], calculate_correlation(data))

    def test_unsupported_method_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_correlation(AnalysisData(), method="spearman")


if __name__ == "__main__":
    unittest.main()
