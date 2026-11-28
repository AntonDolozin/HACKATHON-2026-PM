# Inference modes and claims

The supported default submission is **live deterministic rules**, `LLM_PROVIDER=stub`, `ANALYTICS_ML_ENABLED=false`, `ANALYTICS_EXTRAS=none`. The benchmark and recorded demo use that mode. Live means calculated from the submitted records; it does not imply a trained or generative model. Mock mode returns labelled fixtures and is excluded from accuracy measurement.

The current repository already wires an optional Groq explanation client and an optional scikit-learn confidence companion into prediction. They were retained, not replaced by stubs.

| Option | Enable | Boundary |
| --- | --- | --- |
| Experimental ML | `uv sync --locked --extra ml`, then `ANALYTICS_ML_ENABLED=true`; Docker `ANALYTICS_EXTRAS=ml` | Learns synthetic labels distilled from the rules. May adjust only confidence. Does not validate real-world accuracy or calibrated probabilities. Disabled by default. |
| Groq explanation | `uv sync --locked --extra llm`; `LLM_PROVIDER=groq`, GROQ_API_KEY in local secrets; Docker `ANALYTICS_EXTRAS=llm` | Optional network provider phrases a conclusion. Selected root cause, verdicts and structured evidence references stay rule-owned. Ten-second provider timeout, zero SDK retries; exceptions keep the rule explanation. |
| Both optional extras | Docker `ANALYTICS_EXTRAS=all` | Same limitations; not part of the default benchmark claim. |

Local keys never belong in Git, screenshots or submission archives. No paid provider call is required for reproduction. Groq explanations are untrusted generated text; they are not independent evidence. The ai_review callback remains a low-level optional extension, disabled in the service; no LangGraph workflow is claimed.

Existing mocked provider tests verify invocation, timeout configuration, learned-confidence propagation and explanation fallback. Additional tests verify ML failure preserves the cause. The experimental model's training/CV scores measure agreement with synthetic rule labels, **not application accuracy**. Actual external-provider performance and calibration remain unverified.
