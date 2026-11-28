# Gap analysis resolution — 2026-11-28

Based on the supplied GAP_ANALYSIS_2026-11-28_UK.md, reconciled against base commit **69ef3d5**, which already contained newer optional ML/Groq work than the audit's da9abd2 snapshot. Changes below are a reviewable working-tree update; no new commit, push or remote CI success is implied.

| Audit item | Resolution | Evidence / remaining boundary |
| --- | --- | --- |
| P0-1 measured accuracy | Added 24 frozen synthetic cases, separate gold answers, evaluator and all requested metrics, including symptoms-only ablation. | BENCHMARK_EN.md + benchmark-results.json. 24/24 full-input exact matches, 8/24 symptoms-only. Explicitly not independent held-out/public-data accuracy; real-world validation remains future work. |
| P0-2 unused datasets | Chose the audit's synthetic-only option B; removed 37 unused dataset files and excluded that directory from packaging. | data/README.md documents origin, scope and licensing boundary. No foreign dataset license was invented. |
| P0-3 demo/submission materials | Prepared the three-minute script, screenshots, browser evidence and Devpost handoff. Automated video creation was explicitly excluded by the user; generated recordings were removed. | DEMO_EN.md, docs/demo, DEVPOST_CHECKLIST_EN.md. **Devpost access/submission explicitly excluded by the user; not performed.** |
| P0-4 stale docs | Replaced current verification and workflow reports; fixed README structure/inference claims and statistics descriptions; archived old plans/audits. | TEST_RESULTS_EN.md, FRONTEND_WIRING_REPORT.md, FINANCE_WORKFLOW.md, INTEGRATION.md. Real Redis skip rules are explicit. |
| P1-5 Python metadata | Added contract 0.1 and immutable artifact version/SHA/sourceState to health; build values passed to both Docker images. | Readiness MATCH in live Docker stack; metadata tests. |
| P1-6 wrong routing | Recognize supported finance event semantics; generic source tables retain original IDs and reach generic inference, with a routing-scope note. | test_gap_fixes and two non-finance benchmark cases through Java HTTP. |
| P1-7 half-connected inference | Preserved existing optional integrations; explicit default ML-off, bounded Groq request and fallback; marked ML experimental and corrected calibration claims. | INFERENCE_MODES_EN.md, provider/ML-fallback tests. No independent ML accuracy or external Groq result is claimed. |
| P1-8 missing frontend CI | Added dedicated frontend job and real desktop/mobile Chromium + axe in Docker E2E. | .github/workflows/ci.yml; pnpm lockfile; browser smoke. Local pass, remote run pending push. |
| P1-9 confusing landing page | Added a prominent connected-product entry before the illustrative overview; removed the analysis-only homepage script. | Real first-viewport CTA check at both viewport sizes and screenshots. |
| P2-10 repository hygiene | Removed tracked .DS_Store files, empty main.py, editor settings, unused placeholder template and unreferenced observations.py; added ignore rules. | Git deletion list and packaging tests. Current statistics remains in statistics.py. |
| P2-11 old plans | Explicit historical banners, with links to current docs. | docs/tasks/DR_HOUSE*.md and older audit. |
| P2-12 repeated statistics | Finance skips unused enrichment; generic inference reuses a 32-entry/60-second content-keyed cache with defensive copies. | Cache hit/input-change/expiry/bound tests. |
| P2-13 visual/responsive/accessibility QA | Added actual Chromium desktop/mobile live workflow, screenshots, console/overflow checks and automated axe result-screen scans; fixed discovered contrast issues. | docs/demo/browser-report.json. Not a complete manual accessibility certification. |
| P2-14 unknown demo metadata | Cross-platform launcher reads actual Git SHA/dirty state, passes both build arguments and waits for live readiness. | scripts/start_demo.py. Plain Compose/ZIP without Git/build arguments remains honestly unknown; canonical startup is documented. |

Default submission remains deterministic and synthetic-only. Auth, leaderboards, extra domains and calibration were not added. No team Redis data was deleted; QA owns its separate stack. See TEST_RESULTS_EN.md for fresh counts and the limits of each check.
