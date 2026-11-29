"""Real optional dependencies; all provider HTTP is intercepted locally."""
import json
import math
import unittest
from unittest.mock import patch

import httpx

from analytics_service.models import AnalysisData
from analytics_service.service import Operation, ScriptService
from analytics_service.settings import Settings
from scripts import ml_model


def incident():
    return AnalysisData.model_validate({
        "incidentId": "OPTIONAL-INFERENCE-CHECK",
        "symptoms": ["High response time"],
        "evidence": [
            {"id": "E1", "source": "change-history", "timestamp": "2026-11-28T11:55:00Z",
             "observation": "Retry limit was raised from 3 to 10"},
            {"id": "E2", "source": "application-log", "timestamp": "2026-11-28T12:00:00Z",
             "observation": "Request retries increased significantly"},
            {"id": "E3", "source": "metrics", "timestamp": "2026-11-28T12:05:00Z",
             "observation": "p95 response time rose to 3.2 seconds"},
        ],
    })


def service(**options):
    config = {"mode": "live", "ml_enabled": False, "llm_provider": "stub", **options}
    return ScriptService(Settings(_env_file=None, **config))


def decision(result):
    """Fields the optional explanation/confidence must never rewrite."""
    return (result.incident_id, result.status, result.root_cause, result.root_cause_hypothesis_id,
            result.hypotheses, result.evidence_chain, result.uncertainty)


class OptionalMlTest(unittest.TestCase):
    def test_real_training_and_service_confidence_preserve_the_rule_decision(self):
        # Exercise actual training, CV and sklearn prediction on a small synthetic set.
        model, metrics = ml_model.train(samples=80, seed=17)
        self.assertGreater(metrics["rows"], 0)
        for metric in ("cv_accuracy", "cv_roc_auc", "cv_brier"):
            self.assertTrue(math.isfinite(metrics[metric]), metric)
        data = incident()
        baseline = service(ml_enabled=False).run(Operation.PREDICTION, data)
        self.assertEqual("completed", baseline.status)
        with patch("scripts.ml_model._default_model", return_value=(model, metrics)), \
                patch("scripts.ml_model.confidence_for_result", wraps=ml_model.confidence_for_result) as score:
            result = service(ml_enabled=True).run(Operation.PREDICTION, data)
        score.assert_called_once()
        scored_result, scored_data, observations = score.call_args.args
        expected = ml_model.confidence_for_result(scored_result, scored_data, observations, model=model)
        self.assertIsNotNone(expected)
        self.assertEqual(expected, result.confidence)
        self.assertGreaterEqual(result.confidence, ml_model.PROBABILITY_FLOOR)
        self.assertLessEqual(result.confidence, ml_model.PROBABILITY_CEILING)
        self.assertEqual(decision(baseline), decision(result))


class OptionalGroqTest(unittest.TestCase):
    def setUp(self):
        # Even an SDK transport change must fail locally rather than reach a provider.
        for target in ("socket.socket.connect", "socket.getaddrinfo"):
            blocker = patch(target, side_effect=AssertionError("Unexpected network access in offline test"))
            blocker.start()
            self.addCleanup(blocker.stop)

    def test_real_langchain_and_groq_sdk_use_local_http_response(self):
        data = incident()
        baseline = service().run(Operation.PREDICTION, data)
        reply = "The supplied retry configuration change is the best-supported explanation."
        requests = []

        def send(client, request, **kwargs):
            requests.append(request)
            return httpx.Response(200, request=request, json={
                "id": "chatcmpl-offline-test", "object": "chat.completion", "created": 0,
                "model": "openai/gpt-oss-20b",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": reply}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            })

        with patch.object(httpx.Client, "send", autospec=True, side_effect=send):
            result = service(llm_provider="groq", groq_api_key="offline-test-key").run(Operation.PREDICTION, data)
        self.assertEqual(1, len(requests))
        self.assertEqual("api.groq.com", requests[0].url.host)
        payload = json.loads(requests[0].content)
        self.assertEqual("openai/gpt-oss-20b", payload["model"])
        context = json.loads(payload["messages"][1]["content"])
        self.assertEqual(baseline.root_cause, context["ruleSelectedConclusion"])
        self.assertEqual(reply, result.explanation)
        self.assertEqual("groq", result.meta.llm)
        self.assertEqual(baseline.confidence, result.confidence)
        self.assertEqual(decision(baseline), decision(result))

    def test_real_sdk_timeout_keeps_rule_explanation_without_retrying(self):
        data = incident()
        baseline = service().run(Operation.PREDICTION, data)
        with patch.object(httpx.Client, "send", autospec=True,
                          side_effect=httpx.ReadTimeout("simulated provider timeout")) as send, \
                self.assertLogs("scripts.prediction", level="WARNING"):
            result = service(llm_provider="groq", groq_api_key="offline-test-key").run(Operation.PREDICTION, data)
        self.assertEqual(1, send.call_count)
        self.assertEqual(baseline.explanation, result.explanation)
        self.assertEqual(baseline.confidence, result.confidence)
        self.assertEqual(decision(baseline), decision(result))
        self.assertEqual("none", result.meta.llm)


if __name__ == "__main__":
    unittest.main()
