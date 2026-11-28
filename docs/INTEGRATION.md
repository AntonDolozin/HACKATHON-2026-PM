# Current integration

Java 25 / Spring Boot 3.5.16 serves Thymeleaf and the typed incident/analysis API. Redis persists incidents, atomic indexes, revisions and expiring results. Python 3.13 exposes /health, /v1/imports, /v1/statistics and /v1/predictions. Envelope and contract version remain 0.1. Python never reads Redis or benchmark expected answers.

Run `python scripts/start_demo.py`: it selects live deterministic mode, captures the actual Git SHA/dirty state and bakes metadata into both images. Java readiness checks Redis, Python identity and explicit contract compatibility. A packaged current Python service reports MATCH. Source checkouts without artifact metadata report unknown honestly.

Finance semantic markers route to finance matching; other tables reach generic evidence inference with original record references. Finance prediction skips unused statistics. Generic prediction uses bounded content-keyed statistics reuse (32 entries/60 seconds). Changed data cannot reuse a different input's cached statistics. See [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md).

Default inference is deterministic. Optional ML and Groq paths exist and retain timeout/fallback behavior, but are opt-in and experimental; see [INFERENCE_MODES_EN.md](INFERENCE_MODES_EN.md). Mock results are labelled and never counted as live evaluation. Unknown/mismatched contracts are described in [BACKEND_VERSIONING_SK.md](BACKEND_VERSIONING_SK.md).

CI runs Java with real Redis, Python tests, the synthetic benchmark, simulated-DOM frontend checks and Docker live E2E plus desktop/mobile Chromium and axe checks. Commands and actual evidence are in [TEST_RESULTS_EN.md](TEST_RESULTS_EN.md). Historical team plans are archived under tasks and do not describe current unfinished functionality.
