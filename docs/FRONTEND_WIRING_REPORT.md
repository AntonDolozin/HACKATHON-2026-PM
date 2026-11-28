# Current frontend verification — 2026-11-28

This report supersedes the original frontend wiring audit and its old 51/31 test counts. The original inventory in FRONTEND_WIRING.md is explicitly historical.

The analysis workspace supports sample loading, CSV/JSON normalization, saving, separate statistics/diagnosis calls, current-revision Redis snapshots, partial failures, request IDs, input synchronization and saved-incident restoration. Incident paging uses the bounded cursor API and Load more incidents. Saved incidents outside the first page remain selectable.

The homepage now places **Analyze incident** in a visible product entry before the illustrative dashboard. The product brand is Signal & Sense; illustrative records are not represented as saved incident results. The analysis-only script is no longer loaded on the homepage, eliminating its missing-container browser exception.

Fresh checks: **79 Java tests (all six Redis integration tests enabled), 91 Python tests and 36 simulated-DOM UI checks** passed. Actual Chromium checks at **1440×1000 and 390×844** passed the live sample → Save & analyze flow, evidence references, revision invalidation and insufficient data. No browser console errors or horizontal page overflow were recorded. The connected result screen has zero automated WCAG 2 A/AA axe violations after text-contrast corrections. This limited automated scan does not establish full accessibility compliance.

Screenshots and the browser report are in docs/demo; automated video creation was excluded by the user. Reproduction and measurement scope: [TEST_RESULTS_EN.md](TEST_RESULTS_EN.md). CI runs both the simulated-DOM checks and the real browser smoke on a separate live Docker stack. Publication is confirmed: the frontend and Docker E2E jobs passed for `516f1c7` in [run 46193390412](https://github.com/AntonDolozin/HACKATHON-2026-PM/actions/runs/46193390412). This published run does not include the later uncommitted optional-inference CI job.
