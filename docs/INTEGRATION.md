# Integration decisions and handover

> Current integration state on `main`, checked on 2026-11-28. Finance workflow: [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md).

The attached patch was prepared against an older skeleton. Its runnable demo, finance fixtures, LLM boundary and readiness check have been adapted to the current repository rather than replacing its typed models and dependency setup.

- Domain: finance, illustrated by VIP account closures after gateway maintenance and declined-payment notifications.
- Requests remain synchronous. Connect timeout: 2 seconds; response timeout: 60 seconds, configurable with `ANALYTICS_CONNECT_TIMEOUT` and `ANALYTICS_READ_TIMEOUT`. A response timeout returns HTTP 504. Polling and background jobs are deferred.
- Java 25 is used consistently in Maven, Docker and CI. Spring Boot is upgraded to 3.5.16, whose Java 25 support is documented in the [official requirements](https://docs.spring.io/spring-boot/3.5/system-requirements.html).
- Python keeps `pyproject.toml`, the existing `uv.lock`, Pydantic settings and typed validation. No parallel requirements.txt dependency list was introduced.
- `contracts/` remains the single shared contract directory. The request remains `{"data": {...}}`, and existing evidence-only requests remain accepted. Schemas describe the full envelope and are generated from Python models.
- Docker Compose defaults to `ANALYTICS_MODE=live`. Local Python settings default to `mock` if neither the environment nor the service's local `.env` selects a mode; both supplied `.env.example` files select `live`. To run locally in live mode, copy the service example to `.env` or set `$env:ANALYTICS_MODE = 'live'` before startup. Environment variables override `.env` values. Python `/health` and Java `/api/health/ready` report the actual Python mode.
- In `mock` mode, every demo response has `meta.mode=mock`, `meta.llm=stub` and a generation time. Scores and conclusions in fixtures are illustrative, not measurements. The canonical `request-vip-churn.json` enables the three mock states through `data.mockCase`. Changing the evidence, sources, symptoms, title or initial hypothesis prevents reuse of the canned diagnosis; other mock prediction inputs return an explicit `insufficient_data` response.
- `ANALYTICS_MODE=live` calls `scripts.statistics.run(AnalysisData)` and `scripts.prediction.run(AnalysisData)`. Statistics returns evidence-linked anomaly, temporal-change, correlation, descriptive, and data-quality observations grouped by kind, plus source summaries and a timeline. Data-quality findings include imputations. Prediction receives available statistical observations. Result models and evidence references are checked before returning success. `mockCase` is ignored in live mode.
- `analytics_service/llm.py` provides a deterministic `LlmClient` stub. It makes no network requests and needs no key. No real LLM provider, model training or external inference is connected.
- `/api/health` and Python `/health` report process availability. `/api/health/ready` checks Redis PING and the Python health response with a separate short HTTP timeout, returns 503 if a dependency fails, and reports Python mode. Incident persistence is implemented; readiness itself does not exercise incident writes or certify a trained model.

## Connected frontend and stored incidents

`/statistics` and `/predictions` use the connected `analysis.html` interface and `analysis.js`. The interface imports or loads input, saves an incident through the Java API, runs statistics and diagnosis by incident ID, and renders results. The landing page links directly to `/predictions` through **Analyze incident**.

The browser calls Java only: it loads the synthetic sample, imports JSON/CSV through `/api/imports`, persists incidents in Redis and requests both analyses through Java. Editing a loaded incident creates a new incident when saved. Analysis results are loaded for the current revision only. Readiness and result labels distinguish `live`, `mock`, unavailable and unknown modes.

The homepage remains a separate local illustrative workspace. Its case filters, evidence toggles, local watchlist, methodology dialogs and exports do not claim to read or update saved incidents. Use **Connected** or **Analyze incident** to open the API-backed workflow.

Redis stores incidents, evidence, sources and revision-specific analysis results. An analysis request containing only `incidentId` loads the stored input before calling Python. Adding evidence or a source increments the revision; results from earlier revisions are not returned as current. Python has no direct Redis access.

## Verification and remaining team work

`scripts/smoke.ps1` checks Java-to-Python communication in the selected mode: computed finance results in `live`, or the three labelled canned states in `mock`. The `docker-e2e` CI job starts Compose in `live`, waits for readiness and runs `scripts/regression_diagnosis.py` to check the stored-incident workflow and result invalidation. These checks preserve the existing connected pages and landing-page link.

The expanded regression script also creates an evidence-only incident to exercise the general diagnosis engine. It checks statistical observation use, hypothesis scores/verdicts, heuristic confidence, evidence references, Redis round-tripping and revision invalidation, plus an insufficient-data case with only one source. See [TEST_RESULTS_EN.md](TEST_RESULTS_EN.md) for the tested snapshot and commands.

The statistics and diagnosis owners can continue evolving their typed entry points. The AI owner can replace the LLM stub once the provider and model approach are agreed. The older team plans retain their role assignments; this document and the root README describe current integration behavior.
