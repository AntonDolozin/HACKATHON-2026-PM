# Three-minute demo — 2 - Diamond Dogs

## Start a separate, clean demo

Prerequisites: Docker/Compose, Git, Python. Run from the repository root:

```bash
python scripts/start_demo.py --project diamond-demo-review --app-port 28480 --analytics-port 28401 --redis-port 28479
```

Use a new project name for a fresh empty Redis volume. If diamond-demo-review already exists, choose another name. Do not delete the team's main Redis volume. The launcher selects live deterministic rules, disables optional ML/LLM, captures the actual Git SHA and clean/dirty state, builds both images and waits for health. Open http://localhost:28480/predictions. Readiness must be UP, mode live and Python contractStatus MATCH. A dirty working tree is reported honestly; after the final commit rebuild to capture it.

## Presenter script (180 seconds)

| Time | Action and words |
| --- | --- |
| 0:00–0:20 | Start at /. “Signal & Sense helps investigate an incident using evidence from independent sources.” Click the prominent Analyze incident link. Explain that the overview below the link is illustrative. |
| 0:20–0:40 | Click Load VIP churn sample. “These are synthetic finance records. The initial explanation is a competitor's savings rate.” Show the initial hypothesis and source counts. |
| 0:40–1:05 | Click Save & analyze. “Java stores the incident in Redis. Python calculates statistics and compares supported explanations.” Point out live computed mode and the saved ID/revision. |
| 1:05–1:30 | Show the gateway hypothesis and three client chains. “Maintenance preceded declines and delivered notifications, then closures. CR-001 occurred too late to explain these departures.” Show evidence IDs and uncertainty. Do not claim causal proof or a calibrated probability. |
| 1:30–1:50 | Show timeline and data-quality notes. “Noise and missing information stay visible; a plausible initial story is not accepted automatically.” |
| 1:50–2:10 | Append evidence with the command below, then Load the saved incident. “Revision increased. Old statistics and diagnosis are invalidated, so they cannot masquerade as current results.” |
| 2:10–2:35 | Load the sample again, expand Review or edit input records and remove the source with id push_log from data.sources. Save & analyze. “Without notifications there is insufficient data. The application abstains instead of reusing the previous answer.” |
| 2:35–2:55 | Show BENCHMARK_EN.md: 24 frozen synthetic cases, separated gold labels, full inputs vs symptoms only. “This measures these synthetic scenarios, not independent held-out real-world accuracy.” |
| 2:55–3:00 | “Next: independently labelled incidents, broader domain adapters and external validation.” |

Append evidence from another terminal, replacing INC-001 with the displayed ID:

```powershell
$body = @{id='DEMO-NEW'; source='review'; timestamp='2026-11-28T12:00:00Z'; observation='Additional context after analysis'} | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:28480/api/incidents/INC-001/evidence -ContentType application/json -Body $body
Invoke-RestMethod http://localhost:28480/api/incidents/INC-001/analysis
```

Expected: revision 2, statistics null, diagnosis null. This preserves the incident and its prior evidence.

## Screenshots and browser checks

Desktop/mobile screenshots, result and insufficient-data states, accessibility findings and browser-report.json are in docs/demo. They were captured from the live Java/Python/Redis stack using synthetic inputs. Automated video creation was explicitly excluded by the user; no video is included.

To regenerate screenshots/checks against a dedicated stack:

```bash
pnpm install --frozen-lockfile
pnpm exec playwright install chromium
# Set BASE_URL=http://localhost:28480 and OUTPUT_DIR=docs/demo in your shell.
node scripts/browser_smoke.cjs
```

The script creates only its own synthetic QA incidents. It verifies both viewports, evidence references, revision invalidation, insufficient data, console errors, horizontal overflow and an automated WCAG 2 A/AA scan of the connected result screen. This is not a complete accessibility certification.

## Failure fallback and mock boundaries

If Redis/Python is unavailable, show the saved screenshots and disclose that they are earlier captures. A backup video, if desired, is a manual team task outside this change. The UI readiness indicator must not be described as a successful analysis. Do not switch to a canned result while claiming live calculation.

For labelled mock presentation states, explicitly launch a separate mock stack using ANALYTICS_MODE=mock and the existing smoke script. The launcher above always selects live. Restore live before the judged demo. Screenshots and benchmark use no real LLM or experimental model.

## Submission handoff

See [DEVPOST_CHECKLIST_EN.md](DEVPOST_CHECKLIST_EN.md). Code/media preparation does not establish that Devpost accepted a submission. The original brief's 17:00 deadline and event timezone must be checked in the actual event form; no submission receipt is currently recorded in this repository.
