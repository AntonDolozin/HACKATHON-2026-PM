# Integration verification — 2026-11-28

Environment: Windows, OpenJDK 25.0.1, Maven 3.9.14, CPython 3.13.18 with the existing uv lockfile.

- Java: `mvn -B -ntp package` passed; 12 tests, zero failures. Covers existing pages and API compatibility, typed finance fields, invalid requests, Python failures/timeouts and readiness behavior.
- Python: `python -m unittest discover -s tests -v` passed; 15 tests, zero failures. Covers all shared examples and generated schemas, settings, both API operations, three demo states, unrelated/altered inputs, fixed live dispatch and evidence reference validation.
- Real HTTP: temporarily started packaged Java on port 18080 and Python on port 18001; `scripts/smoke.ps1` passed statistics and all three diagnosis states through Java to Python. The temporary processes were stopped afterward.
- Redis failure: with Redis absent on the test port, `/api/health/ready` correctly returned 503 while analytics remained usable.

Not verified here: a running Redis persistence workflow (not implemented), Docker image builds / complete Compose startup (Docker executable unavailable in this environment), real statistics, an LLM provider, or model accuracy. Demo scores are synthetic fixtures.
