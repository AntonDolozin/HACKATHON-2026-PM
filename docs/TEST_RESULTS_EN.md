# Verification results — 2026-11-28

Original scope: Michaela's frontend audit tasks and the shared QA matrix, based on commit `5535a07` (`car insurance data`) plus the proposed changes. Verification was refreshed on 2026-11-28 against source commit `b83fda2f8905aac75e3862e4e586cccc00507879`, with the uncommitted extension to `scripts/regression_diagnosis.py` described below. Other results retain their original tested snapshot unless explicitly stated.

## Automated checks and their snapshots

| Check | Result | What it establishes |
| --- | --- | --- |
| Java suite, JDK 25 / Maven 3.9.14 | **50 passed, 0 failures, 0 errors — original snapshot; not rerun in this documentation refresh** | Page rendering, finance contracts, incident lifecycle, response validation, readiness and source/evidence revision behavior |
| Python suite, Python 3.13.18 | **76 passed, 0 failures, 0 errors — refreshed at `b83fda2`** | Computed finance rules, typed validation, merged statistics and data quality, statistical inference, heuristic scores/verdicts/confidence, labelled mock states and finance QA checks |
| Isolated Docker E2E, Java/Python/Redis in `live` mode | **60 passed — `b83fda2` plus the expanded regression script** | Finance workflow and evidence-only diagnosis through Java; computed statistics used by diagnosis; scores, verdicts and confidence preserved in Redis; evidence references; revision invalidation; no confident diagnosis from one source |
| Isolated JavaScript checks | **13 passed — original snapshot; not rerun in this documentation refresh** | Homepage readiness labels; diagnosis-only mock/live labels; unknown/mixed modes; unavailable services; storage failure; clearing results |
| `scripts/qa-michaela.ps1` | **Syntax checked in the original pass; full-stack execution not refreshed here** | Repeatable real-HTTP matrix is provided; this is not a claimed Redis/Docker run |

The original Java and Python checks used an isolated source copy; an initially missing `data/` fixture directory was restored before that run passed. The refreshed Python run used the actual repository at `b83fda2`, the existing Python 3.13.18 environment and `python -m unittest discover -s tests` from `services/python-analytics`. It passed all 76 tests. The earlier 69-test result applies to `f868f8e`.

GitHub Actions for `b83fda2` also completed successfully: [Integration checks run 46181236901](https://github.com/AntonDolozin/HACKATHON-2026-PM/actions/runs/46181236901). Its `java`, `python` and `docker-e2e` jobs all passed. That remote run used the previous regression script; the new 60-check version has been verified locally and has not been pushed.

The local Docker run used project `hackathon-vlad-e2e`, app port 28080, Python port 28001 and Redis port 26379. It created synthetic incidents in its own Redis volume. The temporary stack and test volume were removed afterwards; the main stack and its incident data were preserved. No analyzer implementation changed.

### Reproduce the automated checks

From the project root, with JDK 25 and Maven installed:

```powershell
mvn -B -ntp test
```

From `services/python-analytics`:

```powershell
uv run --locked --python 3.13 python -m unittest discover -s tests -v
```

From the project root, with Node.js 18+:

```powershell
node scripts/qa-ui.cjs
```

`qa-ui.cjs` uses a simulated DOM and mocked network responses, not a browser. Responsive rendering and a full visual walkthrough are not established by that check.

### Reproduce the Docker E2E check

From the project root in PowerShell, using an isolated stack:

```powershell
$env:APP_PORT = '28080'
$env:ANALYTICS_PORT = '28001'
$env:REDIS_PORT = '26379'
$env:ANALYTICS_MODE = 'live'
try {
    docker compose -p hackathon-vlad-e2e up -d --build
    if ($LASTEXITCODE -ne 0) { throw 'Compose startup failed' }
    # Wait until /api/health/ready returns UP before running the regression script.
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try {
            $health = Invoke-RestMethod http://localhost:28080/api/health/ready -TimeoutSec 3
            if ($health.status -eq 'UP') { $ready = $true; break }
        } catch {}
        Start-Sleep -Seconds 2
    }
    if (-not $ready) { throw 'Stack did not become ready' }
    uv run --project services/python-analytics --locked python scripts/regression_diagnosis.py --base-url http://localhost:28080
    if ($LASTEXITCODE -ne 0) { throw 'Docker E2E failed' }
} finally {
    docker compose -p hackathon-vlad-e2e down --volumes --remove-orphans
    Remove-Item Env:APP_PORT, Env:ANALYTICS_PORT, Env:REDIS_PORT, Env:ANALYTICS_MODE
}
```

Use a separate PowerShell session for this command. Only the named test project's containers and volume are removed. CI already invokes the same regression script, so the new evidence-only checks join `docker-e2e` when this change is committed and pushed.

## QA matrix from the original verification

| Scenario | Fresh result | Reproducible evidence |
| --- | --- | --- |
| Noisy input | PASS: an unrelated news record does not change the three supported client chains and is not cited as support | `test_finance_qa.FinanceQATest.test_unrelated_noise_preserves_the_three_client_chains` |
| Incomplete input | PASS: removing notification evidence yields `insufficient_data`, null root cause and no chain | `test_finance_qa.FinanceQATest.test_missing_notifications_never_receive_the_original_answer` |
| Misleading initial explanation | PASS: the late competitor-rate record is counter-evidence; the initial explanation remains visible | `test_finance_qa.FinanceQATest.test_late_competitor_change_is_counter_evidence_not_a_cause` |
| Evidence references | PASS: all reported chain references resolve to supplied input records | `test_finance_qa.FinanceQATest.test_every_chain_reference_resolves_to_the_supplied_input` |
| Revision invalidation | PASS at Java API integration-test level: adding evidence increments revision and hides outdated statistics/diagnosis | `IncidentApiTest.analysisByIdUsesStoredEvidenceAndIsOutdatedAfterNewEvidence` and `diagnosisByIdIsStoredAndOutdatedAfterEvidenceChange` |
| Mock versus live | PASS: all three mock states retain mock metadata; live finance returns computed `completed`; UI distinguishes mock/live/unknown/mixed modes | `test_finance_qa.FinanceQATest.test_mock_and_live_are_explicit_and_different` and `node scripts/qa-ui.cjs` |
| Honest landing page | PASS: visible illustrative-data notice, one-click `/predictions` CTA and referenced homepage script | `FrontendPagesTest.overviewLabelsIllustrationsAndOffersOneClickIncidentAnalysis` |

Java persistence tests use the in-memory test repository and a mocked Python HTTP boundary. They verify application behavior, not a fresh connection to a real Redis server. Python finance checks exercise the actual live rules in process; they are not full Java → Python → Redis HTTP tests.

## Previously reported full-stack evidence

The supplied `AUDIT_2026-11-28_EN.md`, auditing commit `5535a07`, reports:

- Java/Python/Redis healthy under Compose, 49 Java and 56 Python tests passing before this change.
- Live VIP churn: `completed`, three client evidence-chain steps, and competitor-rate H1 contradicted.
- Live statistics: 9 observations and 15 timeline entries.
- Adding evidence advanced revision 1 → 2 and made stored statistics/diagnosis null.
- A single unexplained closure returned `insufficient_data` with no root cause.
- Three labelled mock fixtures returned their expected presentation states.

Those are **reported audit results**, not fresh executions by this change. Redis persistence and computed statistics are implemented; the old “not implemented” statements were stale.

## Original real-stack limitations and rerun commands

During the original frontend QA pass, no application readiness response was reachable on local ports 18080 or 8080 and Docker was unavailable on that execution host. This is historical context, not a statement about the current machine. The refresh above ran the Python suite and expanded Docker regression; `qa-michaela.ps1` itself has not been rerun here.

On the demo machine, from the project root:

```powershell
$env:ANALYTICS_MODE = 'live'
docker compose up --build -d --force-recreate
Invoke-RestMethod http://localhost:18080/api/health/ready
powershell -NoProfile -File ./scripts/qa-michaela.ps1 -ExpectedMode live
```

Wait until readiness reports `UP` with Python mode `live`, then run the QA script. Pass `-BaseUrl` if the app uses a different host port. The script creates one labelled synthetic QA incident, checks actual statistics and diagnosis, adds context evidence, and checks that both stored results are invalidated. It does not delete existing incidents or reset the Redis volume.

For the three presentation fixtures, explicitly select mock mode and run the mock branch:

```powershell
$env:ANALYTICS_MODE = 'mock'
docker compose up -d --force-recreate
powershell -NoProfile -File ./scripts/qa-michaela.ps1 -ExpectedMode mock
```

Restore `ANALYTICS_MODE=live` and recreate the services before returning to computed analysis. Shell values can override `.env`/Compose defaults. These commands were documented, not executed during this documentation refresh.

## Limits of these results

Passing synthetic scenario tests is not measured public-data or held-out accuracy. With the optional ML extra installed, diagnosis confidence comes from a classifier trained on simulated labels; without it, confidence remains the deterministic heuristic. Neither is calibrated against confirmed real incidents. No accuracy percentage, statistical causal estimate, real LLM result, new backup recording or Devpost submission is claimed. Public-data evaluation, the separate frontend QA script and visual QA remain outside these checks.
