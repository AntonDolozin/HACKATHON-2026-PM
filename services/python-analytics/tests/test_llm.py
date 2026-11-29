import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from analytics_service.llm import GroqLlmClient, StubLlmClient, get_llm_client
from analytics_service.models import AnalysisData
from analytics_service.models.results import Observation
from analytics_service.settings import Settings
from scripts import prediction


class LlmClientTest(unittest.TestCase):
    def test_groq_client_uses_langchain_and_returns_plain_text(self):
        chat = Mock()
        chat.invoke.return_value = SimpleNamespace(content="Root cause is supported by the supplied evidence.")
        langchain_groq = SimpleNamespace(ChatGroq=Mock(return_value=chat))
        client = GroqLlmClient("test-key", "qwen/qwen3-32b")

        with patch.dict(sys.modules, {"langchain_groq": langchain_groq}):
            conclusion = client.explain({"confidence": 0.72})

        self.assertEqual("Root cause is supported by the supplied evidence.", conclusion)
        langchain_groq.ChatGroq.assert_called_once_with(
            model="qwen/qwen3-32b",
            api_key="test-key",
            temperature=0,
            max_tokens=400,
            timeout=10,
            max_retries=0,
        )
        messages = chat.invoke.call_args.args[0]
        self.assertIn("confidence", messages[1][1])
        self.assertIn("field-role exclusions", messages[0][1])

    def test_gpt_oss_reserves_budget_for_the_final_answer(self):
        chat = Mock()
        chat.invoke.return_value = SimpleNamespace(content="A supported incident conclusion.")
        provider = SimpleNamespace(ChatGroq=Mock(return_value=chat))
        with patch.dict(sys.modules, {"langchain_groq": provider}):
            text = GroqLlmClient("test-key", "openai/gpt-oss-20b").explain({"status": "completed"})
        self.assertEqual("A supported incident conclusion.", text)
        options = provider.ChatGroq.call_args.kwargs
        self.assertEqual("low", options["reasoning_effort"])
        self.assertGreater(options["max_tokens"], 400)
        self.assertEqual(0, options["max_retries"])

    def test_empty_or_missing_groq_content_cannot_claim_a_successful_explanation(self):
        for content in (None, "", "   ", []):
            with self.subTest(content=content):
                chat = Mock()
                chat.invoke.return_value = SimpleNamespace(content=content)
                provider = SimpleNamespace(ChatGroq=Mock(return_value=chat))
                with patch.dict(sys.modules, {"langchain_groq": provider}), self.assertRaisesRegex(ValueError, "empty conclusion"):
                    GroqLlmClient("test-key", "openai/gpt-oss-20b").explain({})

    def test_groq_provider_without_key_falls_back_to_stub(self):
        settings = Settings(_env_file=None, llm_provider="groq")

        self.assertIsInstance(get_llm_client(settings), StubLlmClient)

    def test_groq_provider_uses_configured_secret_and_model(self):
        settings = Settings(
            _env_file=None,
            llm_provider="groq",
            groq_api_key="test-key",
            groq_model="qwen/qwen3-32b",
        )

        client = get_llm_client(settings)

        self.assertIsInstance(client, GroqLlmClient)
        self.assertEqual("groq", client.name)
        self.assertEqual("qwen/qwen3-32b", client.model)


class PredictionConclusionTest(unittest.TestCase):
    def setUp(self):
        self.data = AnalysisData.model_validate(
            {
                "incidentId": "INC-LLM",
                "symptoms": ["High response time"],
                "evidence": [
                    {
                        "id": "E1",
                        "source": "change-history",
                        "timestamp": "2026-11-28T11:55:00Z",
                        "observation": "Retry limit was raised from 3 to 10",
                    },
                    {
                        "id": "E2",
                        "source": "application-log",
                        "timestamp": "2026-11-28T12:00:00Z",
                        "observation": "Request retries increased significantly",
                    },
                    {
                        "id": "E3",
                        "source": "metrics",
                        "timestamp": "2026-11-28T12:05:00Z",
                        "observation": "p95 response time rose to 3.2 seconds",
                    },
                ],
            }
        )
        self.statistic = Observation(
            id="O1",
            kind="temporal_order",
            statement="Retry rate increased from 3 to 10.",
            metric="retry rate",
            value=10,
            baseline=3,
            evidence_ids=["E1", "E2"],
        )

    def test_conclusion_receives_statistics_and_learned_confidence(self):
        class FakeLlm:
            name = "test-llm"

            def explain(self, context):
                self.context = context
                return "Retries are the best-supported explanation, with the supplied statistical increase."

        client = FakeLlm()
        with patch("scripts.ml_model.available", return_value=True), \
                patch("scripts.ml_model.confidence_for_result", return_value=0.74):
            result = prediction.run(
                self.data,
                observations=[self.statistic],
                llm_client=client,
            )

        self.assertEqual("completed", result.status)
        self.assertEqual("Retry configuration change", result.root_cause)
        self.assertEqual(0.74, result.confidence)
        self.assertIn("supplied statistical increase", result.explanation)
        self.assertEqual(0.74, client.context["confidence"])
        self.assertEqual(
            "retry rate",
            client.context["statisticalObservations"][0]["metric"],
        )
        self.assertEqual("Retry configuration change", client.context["ruleSelectedConclusion"])

    def test_llm_failure_keeps_rule_conclusion(self):
        class FailingLlm:
            name = "failing-test-llm"

            def explain(self, context):
                raise TimeoutError("provider unavailable SECRET-SENTINEL-DO-NOT-LOG")

        baseline = prediction.run(
            self.data,
            observations=[self.statistic],
            use_ml=False,
            use_llm=False,
        )
        with self.assertLogs("scripts.prediction", level="WARNING") as logs:
            result = prediction.run(
                self.data,
                observations=[self.statistic],
                use_ml=False,
                use_llm=True,
                llm_client=FailingLlm(),
            )

        self.assertNotIn("SECRET-SENTINEL-DO-NOT-LOG", " ".join(logs.output))
        self.assertEqual(baseline.explanation, result.explanation)
        self.assertEqual(baseline.root_cause, result.root_cause)

    def test_extra_relationships_reach_explanation_without_changing_the_verdict(self):
        class Client:
            name = 'test-llm'
            def explain(self, context):
                self.context = context
                return 'The selected conclusion is unchanged; other measured relationships are context.'
        client = Client()
        baseline = prediction.run(self.data, use_ml=False, use_llm=False)
        anomalies = [Observation(id=f'A{i}',kind='anomaly',statement='Unusual reading',
                                 evidence_ids=['E1']) for i in range(12)]
        pair = Observation(id='P1',description='Replicated association: height and weight; not a causal claim.',
                           metric='height~weight',value=.8,evidence_ids=['E1'])
        result = prediction._llm_conclusion(baseline,self.data,[*anomalies,pair],client)
        supplied = client.context['statisticalObservations']
        self.assertTrue(any(o.get('metric') == 'height~weight' for o in supplied))
        self.assertLessEqual(len(supplied),10)
        self.assertEqual(baseline.root_cause,result.root_cause)
        self.assertEqual(baseline.status,result.status)

    def test_preliminary_small_sample_pairs_reach_context_as_exploratory(self):
        class Client:
            name='test-llm'
            def explain(self,context):
                self.context=context
                return 'Preliminary small-sample association only.'
        client=Client()
        baseline=prediction.run(self.data,use_ml=False,use_llm=False)
        item=Observation(id='E1',description='Exploratory small-sample association; no independent confirmation.',
                         metric='signal~price',value=1.,evidence_ids=['E1'])
        prediction._llm_conclusion(baseline,self.data,[item],client)
        self.assertTrue(any(o.get('metric')=='signal~price' and 'Exploratory' in o.get('description','')
                            for o in client.context['statisticalObservations']))


if __name__ == "__main__":
    unittest.main()