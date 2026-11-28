> **Historical planning/audit snapshot.** Version numbers, unfinished-work statements and test counts below describe an earlier revision, not the current product. See [current README](../../README.md), [current verification](../TEST_RESULTS_EN.md) and [gap resolution](../GAP_RESOLUTION_EN.md).

# Dr. House – Responsibilities for Seven People

Responsibilities are assigned below. Some people contribute to multiple areas. Each assigned person owns their tasks and deliverables.

## 1. Vlad – Integration Lead

**Assigned to:** Vlad

- Run Java, Python, and Redis; maintain configuration and setup instructions.
- Agree the shared API contract and merge completed components.
- **Files:** `compose.yaml`, `README.md`, `application.properties`, Java `analytics/` and `config/`.
- **Deliverable:** the complete application runs according to the README.

## 2. Maksim, Yehor – Java Backend and Redis Developer

**Assigned to:** Maksim, Yehor

- Implement incident/evidence API, validation, Redis reads/writes, and analysis orchestration.
- Mark saved analysis as outdated when evidence changes.
- **Files:** Java `domain/`, `repository/`, `service/`, `server/webservice/`.
- **Deliverable:** incidents persist and the Java API calls Python with the correct evidence.

## 3. Anton – Python Statistics Developer

**Assigned to:** Anton

- Calculate anomalies, missing data, duplicates, and timeline observations.
- Preserve evidence IDs and provide observations to member 4.
- **File:** `services/python-analytics/scripts/statistics.py`.
- **Deliverable:** working statistics output used by diagnosis and the interface.

## 4. Yehor, Anton – Python Diagnosis / AI Developer

**Assigned to:** Yehor (diagnosis), Anton (AI)

- **Yehor:** diagnosis logic, hypothesis comparison, and evidence assessment.
- **Anton:** AI integration, structured model output, and model error handling.

- Compare hypotheses using supporting/contradicting evidence; report missing information.
- Implement diagnosis and connect both fixed operations in `ScriptService.run`.
- **Files:** `scripts/prediction.py`, `analytics_service/service.py` in the Python project.
- **Deliverable:** diagnosis with evidence IDs, alternatives, or `insufficient_data`.

## 5. Anton, Ester – Data and Scenarios Owner

**Assigned to:** Anton, Ester

- Select public data, check usage terms, and normalize incident samples.
- Prepare hidden-cause, obvious-cause, and insufficient-data cases. Keep expected answers outside analyzer inputs.
- **New locations:** `data/samples/`, `data/expected/`, `data/README.md`.
- **Deliverable:** loadable samples for developers and separate expected answers for QA.

## 6. Michaela – Frontend Developer

**Assigned to:** Michaela

- Build incident input, statistics, and diagnosis pages with loading/error states.
- Display hypotheses, evidence, sources, and uncertainty; call the Java API.
- **Files:** `templates/`, `static/`, `PageController.java`.
- **Deliverable:** a user can complete the workflow without developer help.

## 7. Michaela, Olexi – QA and Presentation Owner

**Assigned to:** Michaela, Olexi

- Test features continuously, Redis persistence, Java/Python integration, noise, and missing evidence.
- Record actual accuracy, prepare the pitch, demo script, and backup recording.
- **Files:** `src/test/`, Python `tests/`, new `docs/TEST_RESULTS_EN.md` and `docs/DEMO_EN.md`.
- **Deliverable:** documented test results and a repeatable demo.

## Shared Plan

**Goal:** find hidden root causes from multiple sources. Proposed domain: IT Ops.

**Skeleton:** Java 21 / Spring Boot 3.2.4 + Thymeleaf, Redis, separate Python service. Analytics currently returns 501; persistence is not implemented. Typed contracts are available in `contracts/`; Compose starts Java, Python, and Redis. Python dependencies use `pyproject.toml` and `uv.lock`. Follow the root README for setup.

**Pages:** `/` for input, `/statistics` for observations, `/predictions` for diagnosis. Keep existing analytics routes and the `{"data": {...}}` envelope.

**Order:** agree contracts and samples → develop in parallel → integrate → test → rehearse. Reserve the final 20% of time for fixes and presentation. Member 1 owns integration; members 2–6 deliver components; member 7 checks throughout.

Java paths are under `src/main/java/com/hackathon/app/`; templates and static assets are under `src/main/resources/`. Python paths are under `services/python-analytics/`.

Details: [full plan](DR_HOUSE_FULL_EN.md).
