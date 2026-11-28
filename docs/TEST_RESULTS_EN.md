# Verification results — 2026-11-28

Scope: Michaela's frontend audit tasks and the shared final QA matrix. Base repository commit: `5535a07` (`car insurance data`), followed by the uncommitted changes described below. Results refer to the tested source snapshot, not a newly published release.

## Fresh automated checks

| Check | Result | What it establishes |
| --- | --- | --- |
| Java suite, JDK 25 / Maven 3.9.14 | **50 passed, 0 failures, 0 errors** | Page rendering, finance contracts, incident lifecycle, response validation, readiness and source/evidence revision behavior |
| Python suite, Python 3.13 / locked uv environment | **61 passed** | Computed finance rules, data validation, statistics, missing evidence, labelled mock states and five additional finance QA checks |
| Isolated JavaScript checks | **13 passed** | Homepage readiness labels; diagnosis-only mock/live labels; unknown/mixed modes; unavailable services; storage failure; clearing results |
| `scripts/qa-michaela.ps1` | **Syntax checked; full-stack execution pending** | Repeatable real-HTTP matrix is provided; this is not a claimed Redis/Docker run |

Java and Python tests were run against an isolated copy of the current repository with the proposed changes and all referenced contract/data fixtures. The first Python attempt omitted the copied `data/` fixtures; after restoring those fixtures, the complete suite passed. No production input was changed by the automated suites.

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

## Final QA matrix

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

## Pending real-stack rerun and commands

No application readiness response was reachable on local ports 18080 or 8080 during this pass, and Docker was not available on the execution host. A new real-Redis/Docker run therefore remains pending.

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

Restore `ANALYTICS_MODE=live` and recreate the services before the final computed-analysis demo. Shell values can override `.env`/Compose defaults. These commands were documented, not executed during this pass.

## Limits of these results

Passing synthetic scenario tests is not measured public-data or held-out accuracy. No accuracy percentage, calibrated probability, statistical causal estimate, real LLM result, new backup recording or Devpost submission is claimed. Public-data evaluation, the full-stack rerun, visual QA and presentation/submission deliverables remain separate tasks.
