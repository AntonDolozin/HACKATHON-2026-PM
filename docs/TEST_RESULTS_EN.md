# Verification results — 2026-11-28

## Dataset catalog follow-up — 2026-11-29

Measured on the working tree after adding the local dataset catalog, tabular
diagnosis and the dataset controls. The historical results below are unchanged.

| Check | Fresh result | Evidence and limits |
| --- | --- | --- |
| Python default dependency set | **102 tests passed** | `uv run --locked python -m unittest discover -s tests -q`; includes seven new dataset tests (catalog, sampling, target selection, HTTP errors, association diagnosis, no-outcome profile, empty directory). |
| Java, JDK 25 | **82 passed, 6 skipped** | `mvn -B -ntp test` in the Maven container. The new `DatasetApiTest` covers catalog proxying, sample proxying and input validation. The six skips are the Redis-gated tests; `RUN_REDIS_TESTS=true` was not set for this run. |
| Simulated-DOM frontend | **39 checks passed** | `node scripts/qa-ui.cjs`; three new checks cover catalog population, outcome-column selection and loading a dataset sample through Java. |
| Dataset catalog over HTTP | **37 listed, 36 supported** | `GET /api/datasets`; the only unsupported file is `european_government_debt.parquet` because the runtime has no parquet engine. |
| Dataset request over HTTP | **300 records, 57,702 bytes** | `POST /api/datasets/request {"dataset":"diamonds","limit":300,"target":"price"}`; deterministic sample, provenance marker `dataset:diamonds;rows=300/53940;target=price;timestamp=synthetic`. |
| Dataset diagnosis end to end | **completed, confidence 0.85** | Saved as `INC-010`, then statistics + predictions through Java; root cause `carat is associated with price` (r=+0.91); both results stored for revision 1. |
| Optional Groq paraphrase | **HTTP 200 OK** | `meta.llm=groq`; prompt trimming keeps the statistical context below the provider's input-token limit. Failure still falls back to the rule explanation. |
| Synthetic benchmark | **24/24 exact full-input matches** | `evaluate_diagnosis.py --check`; symptoms-only is 8/24. The dataset branch does not alter these cases. |
| Packaging | **4 tests passed** | Dataset files remain excluded from the submission archive because provenance/licence is not recorded. |

Limits: dataset diagnosis reports an observational association, not a causal
root cause; the sample is deterministic and bounded, not the full table. The
restored datasets have no recorded provenance or licence, so they are not part of
the submission ZIP and no real-world accuracy is claimed.

---

The original gap-resolution checks below tested a working tree based on commit `69ef3d5`. Those changes were later published in `516f1c7`; the optional-inference follow-up is described separately below. Earlier audits and their counts are historical. The original tests ran in an isolated source copy; application E2E used a dedicated Compose project `diamond-gap-qa` at ports 28380/28301/28379. The team's main Redis volume was not reset.

| Check | Fresh result | Evidence and limits |
| --- | --- | --- |
| Python default dependency set | **91 tests passed** | `uv run --locked python -m unittest discover -s tests -v` from services/python-analytics; includes metadata, generic source routing, cache expiry/mutation protection, inference fallbacks and benchmark metric arithmetic. |
| Java, JDK 25 | **79 passed, 0 skipped** | `RUN_REDIS_TESTS=true mvn -B -ntp verify`; six tests owned real Redis processes in Ubuntu/WSL, including restart, TTL, concurrent writes and paging. Without that environment flag, six tests are intentionally skipped. |
| Simulated-DOM frontend | **36 checks passed** | `node scripts/qa-ui.cjs`; includes prominent homepage entry and exclusion of the analysis-only script from /. This is not a browser. |
| Packaging | **4 tests passed** | `python -m unittest discover -s scripts/tests -v`; covers secrets/generated files, removed-dataset exclusion, archive limits and deleted tracked files. |
| Live Java → Python → Redis regression | **60/60 passed** | `python scripts/regression_diagnosis.py --base-url http://localhost:28380`; actual HTTP, finance and generic evidence, persistence and revision invalidation. |
| Synthetic benchmark via Java HTTP | **24/24 exact matches with full inputs** | `uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --base-url http://localhost:28380 --check`. Symptoms-only: 8/24. Separate gold answers, no expected labels sent to the analyzer. See BENCHMARK_EN.md for all metrics, denominators and limitations. |
| Chromium desktop/mobile | **Passed at 1440×1000 and 390×844** | Actual sample/save/analyze flow, evidence references, revision invalidation and insufficient-data scenario; no browser console errors or horizontal overflow. Browser report and screenshots are in docs/demo. |
| Automated accessibility | **0 violations on the connected result screen under WCAG 2 A/AA axe rules, both viewports** | Real test found and prompted fixes to insufficient text contrast. This is not full manual, keyboard/screen-reader or usability certification. |
| Runtime metadata | **UP, live, MATCH** | Both images contain the full base commit SHA and dirty state; Python declares contract 0.1. No secret or repository URL is exposed in build fields. |

## Reproduce

```bash
# From repository root with JDK 25, Redis, Node.js and pnpm available
RUN_REDIS_TESTS=true mvn -B -ntp verify
(cd services/python-analytics && uv run --locked python -m unittest discover -s tests -v)
node scripts/qa-ui.cjs
python -m unittest discover -s scripts/tests -v
uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --check
python scripts/start_demo.py --project diamond-qa --app-port 28380 --analytics-port 28301 --redis-port 28379
python scripts/regression_diagnosis.py --base-url http://localhost:28380
pnpm install --frozen-lockfile
pnpm exec playwright install chromium
BASE_URL=http://localhost:28380 node scripts/browser_smoke.cjs
```

The Python test command needs the service directory on PYTHONPATH if run from the root. The simplest portable alternative is `cd services/python-analytics` then `uv run --locked python -m unittest discover -s tests -v`. In PowerShell set environment variables with `$env:NAME='value'`; use the Redis/WSL setup in BACKEND_STORAGE_SK.md for real Redis tests.

CI defines Java with real Redis, Python and synthetic benchmark, frontend checks, and Docker E2E with real browser/mobile/axe. All four jobs passed for `516f1c7` in [published run 46193390412](https://github.com/AntonDolozin/HACKATHON-2026-PM/actions/runs/46193390412). The Docker regression and browser tests create labelled QA incidents only in the dedicated test stack.

## Optional inference follow-up

Base source: `516f1c758a8749ff69901e0378e59a9e56d6cf19`, plus the uncommitted family-mapping fix, two standard regression tests and three optional integration tests. The ML companion previously failed to recognize specialized retry/deployment hypothesis titles; it now reuses the rule engine's title mapping so those winners retain the configuration-family feature and training label.

- **93 standard Python tests passed** in the default-dependency Python 3.13.18 environment against an isolated source copy.
- **3 optional integration tests passed** with both locked extras installed: real scikit-learn training/CV and confidence propagation, real LangChain/Groq SDK response parsing, and SDK timeout fallback without retries. Provider HTTP is intercepted locally and socket/DNS access is blocked.
- **The same 3 tests passed in the Linux Python Docker image built with `ANALYTICS_EXTRAS=all`**, with container networking disabled (`--network none`). The temporary test container was removed; the team's running services were not changed.
- The additional `optional-inference` CI job installs both extras and runs these three tests. This follow-up has not been committed or pushed, so the published four-job run above does not verify the new job.

Reproduce the optional tests from `services/python-analytics`: `uv run --locked --all-extras python -m unittest discover -s tests_optional -v` after `uv sync --locked --all-extras --python 3.13`. CI sets `OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1` for the small training check. No new real provider evaluation or model calibration is claimed.

## Interpretation

Synthetic correctness is not independent held-out or public-data accuracy. The 24 cases were authored after the rules and include correlated transformations of a repository sample. No external provider evaluation, calibrated confidence, real-world causal estimate or accepted Devpost submission is claimed. Optional ML remains experimental and disabled in these measurements. No external paid/network LLM was invoked.
