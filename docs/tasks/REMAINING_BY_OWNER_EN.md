# Remaining work by owner

**Snapshot:** `main` at the commit that contains the diagnosis duplicate-evidence fix.  
**Purpose:** a truthful handover list, not a new plan. Items already delivered are marked **done**; only open items are listed as remaining.

The current product is deterministic and synthetic-only by default. Optional ML confidence and Groq explanations are experimental and disabled unless explicitly enabled. No measured real-world accuracy is claimed.

> **Dataset follow-up (2026-11-29):** `GET /api/datasets` and
> `POST /api/datasets/request` now sample the 36 readable CSV files restored
> under `services/python-analytics/analytics_service/datasets/` into the shared
> analysis contract, and tabular diagnosis reports measured associations.
> Provenance/licence is still unrecorded and these files remain outside the
> submission ZIP. The list below is updated for this state.

---

## Vlad — Integration Lead

**Done:** Docker Compose, README, health/readiness, build metadata, packaging checks.

**Remaining:**

- [ ] Freeze the submission commit: confirm `main` is clean, record its full SHA, and make sure every teammate's final change is merged.
- [ ] Rebuild the demo stack from that SHA with real metadata:
  `BUILD_COMMIT=$(git rev-parse HEAD) BUILD_SOURCE_STATE=clean docker compose up -d --build`
- [ ] Confirm `/api/health/ready` shows `mode=live`, `contractStatus=MATCH` and the real commit, not `unknown`.
- [ ] Check the local `.env`: it currently sets `ANALYTICS_MODE=mock`, which overrides Compose. Set it to `live` (or remove the override) before the demo.
- [ ] Refresh the test counts in `README.md` / `docs/TEST_RESULTS_EN.md` after the dataset change: Python is now **102 tests**, Java **82**, JS UI **39**.
- [ ] Decide whether the restored third-party datasets stay in the repository or are removed before freeze; if they stay, keep them out of the ZIP until provenance/licence is recorded.
- [ ] Confirm the dataset catalog works from a clean Compose stack: `GET /api/datasets` lists files and `POST /api/datasets/request` returns a sample.
- [ ] Run `python3 scripts/package_submission.py` and confirm the archive is below the form's 35 MB limit.
- [ ] Final integration smoke: Java + Python + Redis from a clean volume, then one real incident end to end.

---

## Maksim — Java Backend and Redis

**Done:** incident/evidence API, validation, Redis persistence, atomic create, pagination, revision invalidation, request limits, concurrent-read protection.

**Remaining:**

- [ ] Run the real Redis suite on the final commit: `RUN_REDIS_TESTS=true mvn -B -ntp verify` and confirm all 82 tests pass with none skipped.
- [ ] Confirm pagination headers and revision invalidation still work on the final build (`/api/incidents?limit=2`, add evidence, reload analysis).
- [ ] No new backend feature is required; avoid changing the contract during the freeze.

---

## Yehor — Diagnosis and Java Backend

**Done in this change:** exact duplicate evidence is collapsed before scoring, so a copied record cannot create a support lead; identical text from independent sources still counts; tests cover both cases; `docs/DIAGNOSIS.md` now documents routing, duplicate handling and current confidence behaviour. **Dataset follow-up:** the tabular adapter and `scripts/dataset_diagnosis.py` rank measured associations for any readable CSV or flat-record JSON, exclude identifier/high-cardinality columns, retain near-perfect associations with a leakage warning, add family-wise permutation and bootstrap-stability checks, return no calibrated confidence, and never claim causation; `scripts/pairwise.py` adds disjoint discovery/confirmation pair search with Holm correction and `scripts/small_samples.py` adds Fisher exact and exact/Monte Carlo tests for small tables; calendar and definition-linked fields are not promoted to explanatory hypotheses. Tests cover completed, insufficient, no-outcome, small-sample, field-role and regression cases.

**Remaining:**

- [x] Re-run the frozen benchmark after any further rule change:
  `uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --check`
  Expected: **24/24** full-input matches; symptoms-only is intentionally lower.
  Done 2026-11-29 on `55cd106`: **24/24** full-input; **8/24** symptoms-only. Evidence-reference validation tests are green in Python and Java.
- [ ] Keep the diagnosis engine stable during the freeze; support QA on edge cases and evidence-reference validation.
- [ ] Do not claim public-data or real-world accuracy; the benchmark is synthetic.

---

## Anton — Statistics and AI Integration

**Done:** statistics observations, evidence-linked timeline, data-quality notes, optional ML confidence and optional Groq explanation with timeout/fallback.

**Remaining:**

- [ ] Keep ML and Groq **off by default** for the demo; no API key should be required.
- [ ] Confirm the final commit includes the optional-inference fix and that the optional-inference CI job is green on that commit. The published four-job run predates this follow-up.
- [ ] State clearly in the pitch that ML is experimental and its `cv_accuracy` is distillation of the rules, not measured project accuracy.
- [ ] No real provider evaluation is required; do not present one as done.

---

## Ester — Data and Scenarios

**Done:** synthetic scenarios, hidden/obvious/insufficient cases, separate expected answers, benchmark cases, synthetic-only provenance statement.

**Remaining:**

- [ ] Record provenance and licence (or a removal decision) for the 36 CSV files restored under `services/python-analytics/analytics_service/datasets/`; `data/README.md` now states the current unverified status.
- [ ] Confirm `data/README.md` remains the final statement of origin, scope and licensing for both the synthetic benchmark and the restored tables.
- [ ] Keep expected labels outside analyzer inputs; do not add labels to request payloads.
- [ ] If the team still wants a public dataset, treat it as a scope decision with a license review, not a last-minute demo change.

---

## Michaela — Frontend

**Done:** product shell, overview, incident library, analysis workspace, evidence interactions, responsive states, browser smoke and axe checks.

**Remaining:**

- [ ] Review the generated screenshots and browser report in `docs/demo` and fix any visual defect before recording.
- [ ] Final pass at 1440, 1024 and 390 px: no horizontal scroll, no dead controls, no console errors.
- [ ] Confirm the first screen makes the connected workflow obvious and the branding is consistent (`Signal & Sense`, not an unrelated dashboard name).
- [ ] Re-run `node scripts/qa-ui.cjs` (currently 39 checks) after the freeze, including the dataset catalog and outcome-column controls.

---

## Olexi — QA and Presentation

**Done:** regression suite (60 checks), browser/mobile/axe checks, demo script, Devpost handoff.

**Remaining:**

- [ ] Clean rehearsal: `docker compose down -v`, start in `live` mode with the final SHA, load the VIP sample, save and analyze, show counter-evidence `CR-001`, evidence chain, uncertainty, revision invalidation and one `insufficient_data` case.
- [ ] Add one dataset demo: select `diamonds`, outcome `price`, load, save and analyze, then state that the result is an observational association (`carat`, r=+0.91), not a causal root cause.
- [ ] Record a 2–3 minute backup video. This is human-only and was explicitly excluded from automated work.
- [ ] Review screenshots and approve the final media set.
- [ ] Submit on Devpost as **2 - Diamond Dogs** with the final SHA, repository link, ZIP, screenshots and video; confirm the team roster and deadline/timezone; keep the accepted-submission receipt.
- [ ] Do not mark the submission complete without a platform receipt.

---

## Cross-team freeze checklist

- [ ] Final `main` SHA recorded; working tree clean.
- [ ] Java 82/82 (6 Redis tests need `RUN_REDIS_TESTS=true`), Python 102/102, JS 39/39, packaging 4/4, regression 60/60, benchmark 24/24.
- [ ] CI green on the final SHA, including the optional-inference job.
- [ ] Live mode, clean Redis, real build metadata.
- [ ] ZIP below 35 MB; video separate.
- [ ] Devpost entry submitted with receipt.
- [ ] Claims match reality: synthetic benchmark, restored third-party tables used only for local profiling, deterministic default, experimental ML, no invented accuracy.

---

*Status snapshot prepared for the team. It does not change ownership or scope.*
