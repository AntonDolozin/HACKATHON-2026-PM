# Integration decisions and handover

> Current finance workflow and computed statistics: [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md). References below to unfinished statistics describe the earlier integration stage.

The attached patch was prepared against an older skeleton. Its runnable demo, finance fixtures, LLM boundary and readiness check have been adapted to the current repository rather than replacing its typed models and dependency setup.

- Domain: finance, illustrated by VIP account closures after gateway maintenance and declined-payment notifications.
- Requests remain synchronous. Connect timeout: 2 seconds; response timeout: 60 seconds, configurable with `ANALYTICS_CONNECT_TIMEOUT` and `ANALYTICS_READ_TIMEOUT`. A response timeout returns HTTP 504. Polling and background jobs are deferred.
- Java 25 is used consistently in Maven, Docker and CI. Spring Boot is upgraded to 3.5.16, whose Java 25 support is documented in the [official requirements](https://docs.spring.io/spring-boot/3.5/system-requirements.html).
- Python keeps `pyproject.toml`, the existing `uv.lock`, Pydantic settings and typed validation. No parallel requirements.txt dependency list was introduced.
- `contracts/` remains the single shared contract directory. The request remains `{"data": {...}}`, and existing evidence-only requests remain accepted. Schemas describe the full envelope and are generated from Python models.
- `ANALYTICS_MODE=mock` is the default. Every demo response has `meta.mode=mock`, `meta.llm=stub` and a generation time. Scores and conclusions in fixtures are illustrative, not measurements.
- The canonical `request-vip-churn.json` enables the three UI demo states through `data.mockCase`. These are canned presentation states against a synthetic sample, not three evaluated datasets. Changing the evidence, sources, symptoms, title or initial hypothesis prevents reuse of the canned diagnosis. Other prediction inputs return an explicit `insufficient_data` response.
- `ANALYTICS_MODE=live` calls `scripts.statistics.run(AnalysisData)` and `scripts.prediction.run(AnalysisData)`. Statistics returns evidence-linked anomaly, temporal-change, correlation, descriptive, and data-quality observations grouped by kind, plus source summaries and a timeline. Data-quality findings include imputations. Prediction receives available statistical observations. Result models and evidence references are checked before returning success. `mockCase` is ignored in live mode.
- `analytics_service/llm.py` provides a deterministic `LlmClient` stub. It makes no network requests and needs no key. No real provider, dataset, training or inference has been added.
- `/api/health` and Python `/health` report process availability. `/api/health/ready` checks Redis PING and the Python health response with a separate short HTTP timeout, returns 503 if a dependency fails, and reports Python mode. It does not certify a trained model or persistent incident storage.

## Remaining team work

The current frontend assets are preserved. The statistics and diagnosis pages still need result rendering and calls to the Java API. Backend owners still need incident persistence and evidence loading from Redis. Statistics and diagnosis owners can continue evolving their typed script entry points. The AI owner can replace the LLM stub after a provider and dataset are chosen.

Use `scripts/smoke.ps1` to demonstrate Java-to-Python communication and all three canned diagnosis states without waiting for the frontend work. The older team plans retain their role assignments; this document and the root README define current integration behavior.
