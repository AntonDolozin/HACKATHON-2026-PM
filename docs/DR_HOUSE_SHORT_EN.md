# Dr. House – Short Plan for Seven People

## Goal and Foundation

Identify a hidden root cause using multiple sources, compare hypotheses, and show evidence. Acknowledge insufficient data. Proposed domain: **IT Ops**.

Current skeleton: **Java 21 / Spring Boot 3.2.4 + Thymeleaf + Redis + a separate Python service**. Java uses port 8080, Python 8001, and Redis 6379. Analytics and persistence are not implemented; analytics endpoints return 501. This status is based on source inspection, not execution.

## Task Assignment

Paths are relative to the repository root. Java packages are under `src/main/java/com/hackathon/app/`.

| # | Name | Role | Tasks and files |
| --- | --- | --- | --- |
| 1 | TBD | Integration | Startup, shared contract, gateway, and timeouts: `compose.yaml`, `application.properties`, `analytics/`, `config/` |
| 2 | TBD | Java + Redis | Incidents, evidence, API, and persistence: `domain/`, `repository/`, `service/`, `server/webservice/` |
| 3 | TBD | Python statistics | Anomalies, data quality, and observations: `services/python-analytics/scripts/statistics.py` |
| 4 | TBD | Python diagnosis / AI | Hypotheses, evidence for/against, and uncertainty: `scripts/prediction.py` and `analytics_service/service.py` within the Python project |
| 5 | TBD | Data | Public sample, format conversion, cases, and separate expected answers; new `data/samples/` and `data/expected/` |
| 6 | TBD | Frontend | Incident selection, statistics, and results: `templates/`, `static/`, `PageController.java` |
| 7 | TBD | QA + presentation | Java/Python tests, live integration, accuracy, demo, and pitch |

## Using the Existing Skeleton

| Page | Content | Existing Java → Python communication |
| --- | --- | --- |
| `/` | Incident selection and data input | Add Java incident API and Redis persistence |
| `/statistics` | Anomalies, data quality, timeline | `POST /api/statistics` → `/v1/statistics` |
| `/predictions` | Diagnosis and hypothesis comparison | `POST /api/predictions` → `/v1/predictions` |

Keep the `{"data": {...}}` envelope. Java will load evidence from Redis and send it to Python. Results should contain a cause or `insufficient_data`, alternatives, and evidence IDs. This behavior still needs implementation. The interface remains Slovak as specified in the original plan; this document is its English version.

## Steps

1. Assign roles, confirm the domain, and agree on the JSON contract.
2. Prepare data and sample responses; develop frontend and Python components in parallel.
3. Implement Redis persistence, both scripts, and their dispatch in `ScriptService.run`.
4. Connect the full workflow; test noise, missing data, and cases where the initial hypothesis is correct.
5. Reserve the final 20% of the remaining time for fixes and presentation.

**Data:** consider [OpenRCA](https://github.com/microsoft/OpenRCA); check usage terms and select a small sample. Label synthetic cases and confirm their eligibility for judging with mentors. Never send expected answers to the analyzer.

**Integration constraints:** Java waits 5 seconds for a Python response, Python accepts at most 1 MiB, and `.env` is not loaded automatically. Health endpoints do not verify working analysis or Redis.

**Done when:** the full workflow works, results include evidence and alternatives, uncertainty is visible, test results are recorded, and the demo is repeatable. Judging: accuracy 35%, hypotheses 25%, explainability 20%, prototype 20%.

Details: [full plan](DR_HOUSE_FULL_EN.md).
