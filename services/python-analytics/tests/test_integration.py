import copy
import json
import unittest
from unittest.mock import patch

from analytics_service.models import AnalysisRequest, DiagnosisResult
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings
from analytics_service.llm import get_llm_client
import test_api

example = test_api.example


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.api = test_api.ApiTest()
        self.payload = example("request-vip-churn.json")

    def call(self, operation="predictions", payload=None, **kwargs):
        return self.api.request("/v1/" + operation, json.dumps(payload or self.payload).encode(), **kwargs)

    def test_all_demo_states_and_statistics_use_typed_contracts(self):
        for case, expected in [("hidden_cause", "root_cause_found"),
                               ("initial_confirmed", "initial_hypothesis_confirmed"),
                               ("insufficient_data", "insufficient_data")]:
            self.payload["data"]["mockCase"] = case
            self.payload["data"]["incidentId"] = "FIN-42"
            status, result = self.call()
            self.assertEqual(200, status)
            self.assertEqual(expected, result["status"])
            self.assertEqual("FIN-42", result["incidentId"])
            self.assertEqual("mock", result["meta"]["mode"])
            self.assertEqual("stub", result["meta"]["llm"])
        status, stats = self.call("statistics")
        self.assertEqual(200, status)
        self.assertEqual(15, stats["dataQuality"]["inputCount"])
        self.assertEqual(5, len(stats["sources"]))

    def test_empty_changed_and_unrelated_inputs_never_get_canned_diagnosis(self):
        changed = copy.deepcopy(self.payload)
        changed["data"]["sources"][0]["records"][0]["status"] = "ok"
        missing = copy.deepcopy(self.payload)
        missing["data"]["sources"] = missing["data"]["sources"][:1]
        for payload in ({"data": {}}, example("analysis-request.json"), changed, missing):
            status, result = self.call(payload=payload)
            self.assertEqual((200, "insufficient_data"), (status, result["status"]))
            self.assertIsNone(result["rootCauseHypothesisId"])
            self.assertEqual([], result["evidenceChain"])

    def test_duplicate_sources_record_ids_bad_time_and_bad_case_are_rejected(self):
        for mutation in ("duplicate_source", "duplicate_record", "timestamp", "mockCase", "nested"):
            payload = copy.deepcopy(self.payload)
            data = payload["data"]
            if mutation == "duplicate_source":
                data["sources"].append(data["sources"][0])
            elif mutation == "duplicate_record":
                data["sources"][1]["records"][0]["id"] = "TX-001"
            elif mutation == "timestamp":
                data["sources"][0]["records"][0]["timestamp"] = "2026-11-28T12:00:00"
            elif mutation == "nested":
                data["sources"][0]["records"][0]["command"] = {"script": "x"}
            else:
                data["mockCase"] = "../../arbitrary"
            self.assertEqual(400, self.call(payload=payload)[0], mutation)

    def test_live_dispatch_passes_typed_data_and_rejects_unknown_evidence(self):
        data = AnalysisRequest.model_validate(self.payload).data
        result = DiagnosisResult.model_validate(example("diagnosis-hidden-cause.json"))
        service = ScriptService(Settings(_env_file=None, mode="live"))
        with patch("scripts.prediction.run", return_value=result) as run:
            self.assertEqual("root_cause_found", service.run(Operation.PREDICTION, data).status)
            run.assert_called_once()
<<<<<<< HEAD
            self.assertEqual((data,), run.call_args.args)
            self.assertIsInstance(run.call_args.kwargs["observations"], list)
=======
            self.assertEqual(data, run.call_args.args[0])
>>>>>>> cb21c8c5b10d7cc789d6ccaac20891554ca1930d
        result.hypotheses[0].supporting_evidence_ids.append("NOT-IN-REQUEST")
        with patch("scripts.prediction.run", return_value=result), self.assertRaises(ValueError):
            service.run(Operation.PREDICTION, data)

    def test_stub_llm_requires_no_key(self):
        client = get_llm_client()
        self.assertEqual("stub", client.name)
        self.assertEqual(3, len(client.generate_hypotheses({})))
