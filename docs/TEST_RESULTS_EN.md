# Verification results — 2026-11-28

Original scope: Michaela's frontend audit tasks and the shared QA matrix, based on commit `5535a07` (`car insurance data`) plus the proposed changes. Python verification was refreshed on 2026-11-28 against clean source commit `f868f8e2248379f4c01cb5a84edcc1258bceb904`. Other results below retain their original tested snapshot unless explicitly stated.

## Automated checks and their snapshots

| Check | Result | What it establishes |
| --- | --- | --- |
| Java suite, JDK 25 / Maven 3.9.14 | **50 passed, 0 failures, 0 errors — original snapshot; not rerun in this documentation refresh** | Page rendering, finance contracts, incident lifecycle, response validation, readiness and source/evidence revision behavior |
| Python suite, Python 3.13.18 | **69 passed, 0 failures, 0 errors — refreshed at `f868f8e`** | Computed finance rules, typed validation, merged statistics and data quality, missing evidence, labelled mock states and finance QA checks |
| Isolated JavaScript checks | **13 passed — original snapshot; not rerun in this documentation refresh** | Homepage readiness labels; diagnosis-only mock/live labels; unknown/mixed modes; unavailable services; storage failure; clearing results |
| `scripts/qa-michaela.ps1` | **Syntax checked in the original pass; full-stack execution not refreshed here** | Repeatable real-HTTP matrix is provided; this is not a claimed Redis/Docker run |

The original Java and Python checks used an isolated source copy; an initially missing `data/` fixture directory was restored before that run passed. The refreshed Python run used the actual repository at `f868f8e`, the existing Python 3.13.18 environment and `python -m unittest discover -s tests` from `services/python-analytics`. It passed all 69 tests. No application code or production input was changed by this documentation refresh.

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

During the original frontend QA pass, no application readiness response was reachable on local ports 18080 or 8080 and Docker was unavailable on that execution host. This is historical context, not a statement about the current machine. The documentation refresh reran the Python suite only; it does not claim a new execution of `qa-michaela.ps1`. The repository now also has a `docker-e2e` CI job that runs the stored-incident regression script against Compose in `live` mode.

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

Passing synthetic scenario tests is not measured public-data or held-out accuracy. No accuracy percentage, calibrated probability, statistical causal estimate, real LLM result, new backup recording or Devpost submission is claimed. Public-data evaluation, the full-stack rerun, visual QA and presentation/submission deliverables remain separate tasks.
