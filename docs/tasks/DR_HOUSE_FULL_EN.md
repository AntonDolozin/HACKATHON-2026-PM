> **Historical planning/audit snapshot.** Version numbers, unfinished-work statements and test counts below describe an earlier revision, not the current product. See [current README](../../README.md), [current verification](../TEST_RESULTS_EN.md) and [gap resolution](../GAP_RESOLUTION_EN.md).

# Dr. House – Detailed Plan Based on the Current Skeleton

## Assigned Team Responsibilities

Responsibilities are assigned below. Some people contribute to multiple areas. Each assigned person is responsible for implementation, verification, and handover within their area. In role 4, Yehor owns diagnosis and Anton owns AI integration.

| # | Name | Role | Main responsibility |
| --- | --- | --- | --- |
| 1 | Vlad | Integration and operations | Process startup, configuration, shared contract, and integration |
| 2 | Maksim, Yehor | Java backend and Redis | Incidents, evidence, API, and persistence |
| 3 | Anton | Python statistics | Normalized observations, anomalies, and data quality |
| 4 | Yehor (diagnosis), Anton (AI) | Python diagnosis / AI | Hypotheses, assessment, and result explanations |
| 5 | Anton, Ester | Data and scenarios | Public data, format conversion, and expected results |
| 6 | Michaela | Frontend and UX | All three pages and integration with the Java API |
| 7 | Michaela, Olexi | QA and presentation | Testing, evaluation, demo, and pitch |

### 1. Vlad – Integration and Operations

**Assigned to:** Vlad

**Deliverable:** A runnable integrated application, documented setup, and an agreed API contract.

**Coordination:** Members 2–6 provide components; coordinate their interfaces from the start.

**Files you own or coordinate:** `compose.yaml`, `pom.xml`, `README.md`, `src/main/resources/application.properties`, `src/main/java/com/hackathon/app/config/AnalyticsConfiguration.java`, and the `analytics/` package.

- [ ] Verify local startup of Java, Python, and Redis.
- [ ] Finalize the input/output contract with members 2–5.
- [ ] Coordinate changes to `AnalyticsGateway`, `HttpAnalyticsGateway`, and shared configuration.
- [ ] Set the analysis time budget. Current HTTP timeouts are 2 seconds for connection and 5 seconds for the response. Longer analysis requires adjustment or an asynchronous workflow.
- [ ] Maintain startup instructions and merge small pull requests regularly.

**Done when:** the complete workflow works and another member can run it using the README.

### 2. Maksim, Yehor – Java Backend and Redis

**Assigned to:** Maksim, Yehor

**Deliverable:** Working incident API, Redis persistence, and Java-side analysis orchestration.

**Coordination:** Agree inputs with member 5 and the Python contract with members 3–4; give member 6 sample responses early.

**Existing locations:** `src/main/java/com/hackathon/app/domain/`, `repository/`, `service/`, `server/webservice/AnalyticsController.java`, and `AnalyticsExceptionHandler.java`.

**Proposed new files:** `Incident.java`, `Evidence.java`, `IncidentRepository.java`, `IncidentService.java`, and `IncidentController.java` in their respective packages.

- [ ] Implement incident creation, retrieval, and evidence submission.
- [ ] Store incidents and results using `StringRedisTemplate`; automatic Redis repositories are disabled.
- [ ] Agree on JSON serialization, key naming, and optional TTLs. Use the key builders in `RedisKeys` and the versioning rules in `docs/REDIS_SK.md`.
- [ ] Invalidate previous results or mark them as outdated when evidence changes.
- [ ] Load incident data before analysis and send it through the existing gateway.
- [ ] Extend validation and error mapping. Python input errors 400/413 are preserved, 501 stays 501, other upstream errors become 502, and unavailability becomes 503. Errors share a requestId and details envelope.

**Done when:** an incident can be loaded from Redis after a page refresh and analysis uses the correct evidence.

### 3. Anton – Python Statistics

**Assigned to:** Anton

**Deliverable:** A working statistics function returning anomalies and data-quality observations with evidence IDs.

**Coordination:** Use normalized samples from member 5; provide the output schema to members 4 and 6.

**Existing files:** `services/python-analytics/scripts/statistics.py` and tests under `services/python-analytics/tests/`.

- [ ] Implement `run(data)` for the agreed evidence format.
- [ ] Summarize sources, time ranges, missing records, and duplicates.
- [ ] Calculate simple changes and anomalies appropriate to the selected data.
- [ ] Return structured observations referencing the original evidence IDs.
- [ ] Handle empty input and invalid timestamps.

**Done when:** statistics provide verifiable observations usable by both the page and the diagnosis logic.

### 4. Yehor, Anton – Python Diagnosis / AI

**Assigned to:** Yehor, Anton

**Responsibility split:** Yehor – diagnosis logic, hypothesis comparison, and evidence assessment. Anton – AI integration, structured model output, and model error handling.

**Deliverable:** A working diagnosis function returning hypotheses, evidence references, and uncertainty.

**Coordination:** Use data from member 5 and observations from member 3; coordinate response format with members 2 and 6.

**Existing files:** `services/python-analytics/scripts/prediction.py`, plus `analytics_service/service.py` and, if needed, `analytics_service/api.py` within the same Python project.

- [ ] Implement `run(data)` and compare multiple hypotheses.
- [ ] Use statistical observations. For the MVP, `prediction.run(data)` can call a shared statistics function on the same evidence.
- [ ] Include the initial obvious explanation and alternatives. Accept the initial explanation when the evidence supports it.
- [ ] List supporting evidence, contradicting evidence, and missing information for each hypothesis. Consider event order; correlation alone does not establish causation.
- [ ] Connect both fixed operations in `ScriptService.run`. Input must not select an arbitrary script or command.
- [ ] Verify that referenced evidence IDs exist. Return `insufficient_data` when evidence is inadequate.
- [ ] If using an LLM, handle invalid output, timeouts, and provider outages. Keep the API key on the server.

**Done when:** `/v1/predictions` returns an evidence-based result instead of 501. Coordinate statistics integration with member 3.

### 5. Anton, Ester – Data and Scenarios

**Assigned to:** Anton, Ester

**Deliverable:** Loadable incident samples, documented provenance, and separate expected answers.

**Coordination:** Agree the evidence format with members 2–4; provide expected answers separately to member 7.

**Proposed new locations:** `data/samples/`, `data/expected/`, and `data/README.md`.

- [ ] Select a small public sample; [OpenRCA](https://github.com/microsoft/OpenRCA) is a candidate for IT Ops.
- [ ] Check availability and usage terms, and document provenance.
- [ ] Convert inputs into the common format while preserving source, timestamp, and evidence ID.
- [ ] Prepare a hidden-cause case, a case where the initial explanation is correct, and a variant with insufficient data.
- [ ] Keep expected answers separate from analyzer inputs. Reserve at least one case that is not used for tuning.
- [ ] Label synthetic cases and confirm their eligibility for judging with the mentors.

**Done when:** the team has loadable incidents and QA has separate expected results.

### 6. Michaela – Frontend and UX

**Assigned to:** Michaela

**Deliverable:** Three connected pages: incident input, statistics, and explained diagnosis.

**Coordination:** Start with agreed sample responses; connect to member 2’s Java API when ready.

**Existing files:** `src/main/resources/templates/index.html`, `placeholder.html`, `fragments/header.html`, `fragments/footer.html`, `static/css/app.css`, and `src/main/java/com/hackathon/app/server/controller/PageController.java`.

**Proposed new files:** `templates/statistics.html`, `templates/predictions.html`, and `static/js/app.js` under `src/main/resources/`.

- [ ] Show incident selection and data input on the home page. Prepared JSON and sample selection are sufficient for the MVP.
- [ ] Replace the shared placeholder with dedicated statistics and diagnosis pages.
- [ ] Preserve the selected incident during navigation, for example with an `incidentId` parameter.
- [ ] Display supporting and contradicting evidence, alternatives, sources, and missing information.
- [ ] Implement loading, empty-result, and error states. The browser calls the Java API.
- [ ] Apply consistent Slovak interface text, `lang="sk"`, navigation, and titles, as specified in the Slovak plan.

**Done when:** a user can move from incident selection to an explained result without developer assistance.

### 7. Michaela, Olexi – QA and Presentation

**Assigned to:** Michaela, Olexi

**Deliverable:** Acceptance test results, a demo script, presentation, and backup recording.

**Coordination:** Start acceptance criteria immediately; evaluate data from member 5 and integrated features as they arrive.

**Existing files:** `src/test/java/com/hackathon/app/ApplicationSkeletonTest.java` and `services/python-analytics/tests/test_api.py`.

**Proposed new files:** `docs/TEST_RESULTS_EN.md` and `docs/DEMO_EN.md`, or the corresponding `_SK.md` files if the team keeps those documents in Slovak.

- [ ] Prepare acceptance cases from the start and test new components continuously.
- [ ] Update tests that currently expect 501 after implementation. Retain contract, invalid-input, and unavailable-service tests.
- [ ] Verify actual Redis reads/writes and live Java → Python communication.
- [ ] Test noise, missing evidence, contradictions, record ordering, and isolation between incidents.
- [ ] Compare symptom-only analysis against analysis using all sources on the same cases. Report the number of cases and correct answers.
- [ ] Prepare a short pitch and backup recording. Label saved results as demonstrations.

**Done when:** measured results are documented and the demo is repeatable.

## Goal

Build a working prototype that connects different data sources, compares hypotheses, and identifies the hidden root cause of a problem. The result must include verifiable evidence, alternative explanations, and missing information.

**Proposed domain: IT Ops**, focusing on application incidents. The team should confirm the domain before preparing the final dataset.

Example development scenario: an application slows down and CPU usage rises. The initial explanation is increased traffic. However, logs, metrics, and change history reveal that a configuration change increased request retries and overloaded a downstream service. This is a synthetic example and must be labelled accordingly.

## Current Skeleton: Verified from Source

This plan uses the current project skeleton. Typed Java/Python models, shared examples and schemas in `contracts/`, locked Python dependencies, and a three-service Compose configuration are available. Calculations and Redis persistence are still unimplemented. All paths below are relative to the repository root unless stated otherwise.

| Component | Current state | Work to add |
| --- | --- | --- |
| Java 21, Spring Boot 3.2.4, Maven | Project under `com.hackathon.app` | Domain objects and application use cases |
| Thymeleaf | Pages `/`, `/statistics`, `/predictions` | Input form, evidence overview, and results |
| Redis | Configuration, `StringRedisTemplate`, Docker Compose | Actual incident reads and writes |
| Java → Python | Typed `AnalyticsGateway`, request validation, and shared schemas | Implement analysis orchestration |
| Python | Separate WSGI process, Pydantic models/settings, and `uv.lock` | Calculations and hypothesis comparison |
| Scripts | `statistics.py` and `prediction.py` are stubs | Implement `run(data)` and connect the scripts to the service |
| Tests | Infrastructure and API contract tests | Functional tests, Redis integration, and analysis quality |

PostgreSQL, JPA, and game logic are absent from this skeleton. The domain/repository layers now include `AnalysisVersion` and `RedisKeys` conventions; actual incident persistence and application orchestration remain unimplemented.

## Architecture and Existing Pages

The browser communicates with the Java application on port **8080**. The planned Java implementation will manage incidents, prepare data, and store it in **Redis on port 6379**. Calculations are sent over HTTP to the **Python service on port 8001**. Python currently has no Redis connection; Java supplies its input data.

| Existing page | Proposed purpose |
| --- | --- |
| `/` | Select or create an incident and add data |
| `/statistics` | Review sources, anomalies, missing data, and the timeline |
| `/predictions` | Compare hypotheses and view the incident diagnosis |

Keep the existing URLs. The Slovak plan proposes a Slovak interface, including `lang="sk"`, navigation, and titles; the last page can be labelled “Diagnostika.” This English document preserves that implementation choice.

## API: Existing Routes and Proposed Additions

| Existing Java route | Existing Python route | Current state / planned work |
| --- | --- | --- |
| `GET /api/health` | `GET /health` | Separate process checks; they do not verify Redis or model functionality |
| `POST /api/statistics` | `POST /v1/statistics` | Currently 501; implement statistics and data quality |
| `POST /api/predictions` | `POST /v1/predictions` | Currently 501; implement hypothesis comparison |

Keep the existing request envelope: `{"data": {...}}`. Typed input and result models are defined in `contracts/`; both languages test the same JSON examples. Refine this contract jointly when domain requirements change.

**Proposed new Java routes, still to be implemented:**

| Method and route | Purpose |
| --- | --- |
| `GET /api/incidents` | List incidents |
| `POST /api/incidents` | Create an incident |
| `GET /api/incidents/{id}` | Retrieve incident details |
| `POST /api/incidents/{id}/evidence` | Add evidence |

Proposed flow: the browser sends `{"data":{"incidentId":"INC-001"}}` to an existing analytics route. Java validates the ID, loads current evidence from Redis, and sends expanded `data` to Python. Add this behavior to the Java `service/` layer; the current controller only forwards requests.

### Proposed Java → Python Input

```json
{
  "data": {
    "incidentId": "INC-001",
    "symptoms": ["High response time"],
    "evidence": [
      {
        "id": "E1",
        "source": "application-log",
        "timestamp": "2026-11-28T12:00:00Z",
        "component": "api",
        "observation": "The number of request retries increased significantly"
      }
    ]
  }
}
```

### Proposed Diagnosis Result

```json
{
  "incidentId": "INC-001",
  "status": "insufficient_data",
  "rootCause": null,
  "hypotheses": [
    {
      "id": "H1",
      "title": "Change to request retry settings",
      "supportingEvidenceIds": ["E1"],
      "contradictingEvidenceIds": [],
      "missingInformation": ["Configuration change history"]
    }
  ],
  "explanation": "An increase in retries alone does not establish the original cause."
}
```

These examples match the shared models; calculation responses remain unimplemented. See `contracts/` for the statistics result, data-quality fields, timeline, and JSON Schemas.

## Implementation Order and Dependencies

1. **First 30–45 minutes:** assign roles, confirm the domain and data, and agree on shared JSON examples. Member 1 verifies startup.
2. **First working flow:** member 2 implements incidents and Redis; member 6 uses sample responses; members 3 and 4 implement the agreed inputs supplied by member 5.
3. **Integration:** connect real statistics and diagnosis through the existing gateway. Verify persistence and outdated results after evidence changes.
4. **Quality checks:** member 7 tests cases not used for tuning, noisy data, and insufficient information.
5. **Final 20% of the remaining time:** fixes, presentation preparation, and demo rehearsal.

Dependencies: data and the shared contract unblock Python and frontend work. Member 4 owns the shared `ScriptService.run`, member 1 owns the HTTP adapter, and member 2 owns the Java API. Coordinate changes to these files.

## Startup and Checks

Local development requires JDK 21, Maven 3.6.3+, Python 3.10+, and uv. Python dependencies are declared in `pyproject.toml` and locked in `uv.lock`. Alternatively, run all three services with `docker compose up --build`; see the root README. The following steps start Java and Python locally with Redis in Docker.

Start Redis from the repository root:

```bash
docker compose up -d redis
```

In a second terminal, starting from the repository root:

```bash
cd services/python-analytics
uv sync --locked
uv run --locked python -m analytics_service
```

In a third terminal, from the repository root:

```bash
mvn spring-boot:run
```

Open `http://localhost:8080`. Health routes are `http://localhost:8080/api/health` and `http://127.0.0.1:8001/health`. Functional verification must also cover Redis and real analysis.

Run Java tests from the repository root:

```bash
mvn test
```

Run Python tests from `services/python-analytics`:

```bash
uv run --locked python -m unittest discover -s tests -v
```

Compose reads the root `.env`; local Python reads `.env` from its working directory using validated settings. Local Java reads process environment variables directly. Python defaults to a 1 MiB body limit, configurable with `ANALYTICS_MAX_BODY_BYTES`. Compose now starts Java, Python, and Redis. Update `uv.lock` when Python dependencies change.

## Minimum Deliverable

- [ ] Runnable project and current setup instructions.
- [ ] Incident selection, multiple data sources, and working Redis persistence.
- [ ] Real results from both Python operations instead of 501.
- [ ] Hypothesis comparison and verifiable evidence references.
- [ ] Clear uncertainty when data is missing or contradictory.
- [ ] Quality tests, recorded results, and a working demo.

Judging priorities: root-cause accuracy **35%**, hypothesis testing **25%**, explainability **20%**, prototype **20%**. Leave authentication, leaderboards, and additional domains until the main workflow is complete.

## Demo and Collaboration

Demo sequence: symptoms and initial hypothesis → additional source → specific evidence that changes the conclusion → result and alternatives → insufficient-data variant → measured results.

Each task has an owner, a separate branch, and small pull requests. Keep keys and passwords out of Git. Dataset answers must not appear in analyzer inputs. Before submission, check any additional requirements in the separate HTML brief, which was not among the available source materials.
