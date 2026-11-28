# Inference modes and claims

The supported default submission is **live deterministic rules**, `LLM_PROVIDER=stub`, `ANALYTICS_ML_ENABLED=false`, `ANALYTICS_EXTRAS=none`. The benchmark and recorded demo use that mode. Live means calculated from the submitted records; it does not imply a trained or generative model. Mock mode returns labelled fixtures and is excluded from accuracy measurement.

The current repository already wires an optional Groq explanation client and an optional scikit-learn confidence companion into prediction. They were retained, not replaced by stubs.

| Option | Enable | Boundary |
| --- | --- | --- |
| Experimental ML | `uv sync --locked --extra ml`, then `ANALYTICS_ML_ENABLED=true`; Docker `ANALYTICS_EXTRAS=ml` | Learns generator-provided cause labels from synthetic incidents, using rule-engine hypotheses and features. May adjust only confidence. Does not validate real-world accuracy or calibrated probabilities. Disabled by default. |
| Groq explanation | `uv sync --locked --extra llm`; `LLM_PROVIDER=groq`, GROQ_API_KEY in local secrets; Docker `ANALYTICS_EXTRAS=llm` | Optional network provider phrases a conclusion. Selected root cause, verdicts and structured evidence references stay rule-owned. Ten-second provider timeout, zero SDK retries; exceptions keep the rule explanation. |
| Both optional extras | Docker `ANALYTICS_EXTRAS=all` | Same limitations; not part of the default benchmark claim. |

Local keys never belong in Git, screenshots or submission archives. No paid provider call is required for reproduction. Groq explanations are untrusted generated text; they are not independent evidence. The ai_review callback remains a low-level optional extension, disabled in the service; no LangGraph workflow is claimed.

Existing mocked provider tests verify invocation, timeout configuration, learned-confidence propagation and explanation fallback. Additional tests verify ML failure preserves the cause. The experimental model's training/CV scores measure performance on generator-labelled synthetic cases, **not real-world application accuracy**. Actual external-provider performance and calibration remain unverified.

## Optional dependency checks

CI also defines an `optional-inference` job with the locked `ml` and `llm` extras. Its three tests run real scikit-learn training/CV and confidence prediction through `ScriptService`, and the real LangChain/Groq SDK through intercepted HTTP responses. The SDK timeout test verifies fallback without retrying. Socket/DNS access is blocked in the provider tests; no API key, paid call or external provider availability is needed.

From `services/python-analytics`:

```powershell
uv sync --locked --all-extras --python 3.13
uv run --locked --all-extras python -m unittest discover -s tests_optional -v
```

The standard suite remains `python -m unittest discover -s tests` with default dependencies. It includes regression coverage for retry/deployment hypothesis titles: these must retain the configuration family in ML features and synthetic labels. Optional tests establish dependency compatibility and integration behavior, not ML accuracy, calibration or real Groq response quality. The default runtime mode remains ML-off and `LLM_PROVIDER=stub`.
