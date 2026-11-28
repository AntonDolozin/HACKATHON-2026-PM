# Codex task — wire every frontend control to real project behaviour

## Repository

`/home/cracked/HACKATHON-2026-PM`

Stack: Java 25 / Spring Boot 3.5.16 / Thymeleaf / Redis, plus a separate Python 3.13 analytics service. The browser talks **only to Java**. Java calls Python over HTTP. Incidents and analysis results are stored in Redis per revision. `ANALYTICS_MODE=live` computes results; `ANALYTICS_MODE=mock` returns labelled canned fixtures.

Pages:

- `/` — overview / illustrative workspace.
- `/statistics` and `/predictions` — both render the connected incident-analysis page.
- `/api/...` — Java HTTP API.

Key locations:

- `src/main/resources/templates/`
- `src/main/resources/static/js/`
- `src/main/resources/static/css/`
- `src/main/java/com/hackathon/app/server/`
- `src/main/java/com/hackathon/app/service/`
- `src/main/java/com/hackathon/app/repository/`
- `src/main/java/com/hackathon/app/analytics/`
- `contracts/`
- `services/python-analytics/`
- `src/test/` and `services/python-analytics/tests/`
- `docs/`

## Goal

Make every interactive control in the frontend do the correct thing for this project.

That includes every button, link, form control, select, file input, checkbox, dialog action, navigation item, filter, search field, export action, and call-to-action. No dead buttons, no fake success messages, no broken navigation, no control that silently does nothing.

The connected workflow must use the real Java API and Redis persistence. Purely local UI controls (filters, dialogs, watchlist, local search) must still behave consistently and be clearly local, not pretend to be backend operations.

## Non-negotiable constraints

1. Do **not** rewrite the UI or change its visual design language.
2. Do **not** delete, revert, or overwrite teammates' work.
3. Do **not** change the shared contracts, Redis key conventions, or API envelope unless absolutely necessary. If a change is necessary, update schemas, Java models, Python models, tests, and docs together.
4. The browser must **never** call the Python service directly. All browser traffic goes through Java.
5. Preserve `mock` vs `live` truthfulness. Never present canned data as computed analysis.
6. Use the existing architecture and patterns. No new frontend framework, no new state library, no build step unless already present.
7. Keep Java 25, Spring Boot 3.5.16, Python 3.13, vanilla JavaScript, Thymeleaf and Redis.
8. No secrets, API keys, external network calls, or real personal data in tests.
9. Use `textContent` for user-controlled values. Do not inject user data with `innerHTML`.
10. Every asynchronous action must have a disabled/loading state, a visible success outcome, and a visible error outcome.

## Phase 1 — audit before changing code

Read the relevant code first:

- `README.md`, `docs/FINANCE_WORKFLOW.md`, `docs/DIAGNOSIS.md`, `docs/INTEGRATION.md`, `docs/REDIS_SK.md`
- `contracts/README.md` and the schemas/examples
- Java controllers, services, repository, gateway and validators
- `src/main/resources/templates/**/*.html`
- `src/main/resources/static/js/*.js`
- existing Java, Python and JavaScript tests

Then produce a complete control inventory. For every interactive element record:

| Field | Meaning |
|---|---|
| Page | `/`, `/statistics`, `/predictions` |
| Selector | id, class, `data-*`, or stable selector |
| Label | visible text / aria-label |
| Control type | button, link, input, select, checkbox, dialog action |
| Current handler | function or “none” |
| Expected behaviour | what should happen in this product |
| Backend endpoint | exact Java endpoint, or “local UI only” |
| Current status | works / broken / missing / decorative |
| Priority | P0 / P1 / P2 |

Include navigation, sidebar items, CTA buttons, sample loading, file import, saved-incident loading, save, analyze, filters, search, watchlist, export, methodology/help dialogs, dialog close, scenario selection, active states, and any button rendered dynamically.

Write the inventory and assumptions to `docs/FRONTEND_WIRING.md`.

Run the baseline checks before editing:

```bash
mvn -B -ntp test
cd services/python-analytics
uv run --locked python -m unittest discover -s tests
```

If Docker is available:

```bash
cd /home/cracked/HACKATHON-2026-PM
ANALYTICS_MODE=live docker compose up -d --build
python3 scripts/regression_diagnosis.py
```

Report baseline failures before fixing anything.

Then produce a short implementation plan grouped by P0/P1/P2. Proceed with implementation in the same run unless a genuine product decision cannot be inferred.

## Phase 2 — implement behaviour

### P0 — core connected workflow

These must work end to end:

1. **Load sample**
   - Calls `GET /api/samples/vip-churn`.
   - Populates title, symptoms, initial hypothesis, evidence and sources.
   - Shows a clear “sample loaded” state.
   - Does not silently overwrite unsaved work without warning.

2. **Import JSON / CSV**
   - Calls `POST /api/imports` with the file content and correct format.
   - Shows validation errors from the server.
   - Enforces the existing size/row limits.
   - Populates the editor only after a successful import.

3. **Save incident**
   - Calls `POST /api/incidents`.
   - Sends title, symptoms, initial hypothesis, evidence and sources.
   - Shows the new incident id and revision.
   - Adds the incident to the saved list without a full page reload.
   - Handles `400`, `409`, `413`, `503`.

4. **Save and analyze**
   - Saves first, then calls `POST /api/statistics` and `POST /api/predictions` with `{ "data": { "incidentId": "..." } }`.
   - Renders statistics, timeline, hypotheses, evidence chain, uncertainty and data-quality limitations.
   - Labels mock vs live correctly.
   - Shows partial success if one operation fails but the other succeeds.
   - Never displays stale results from a previous incident.

5. **Load saved incident**
   - Calls `GET /api/incidents/{id}` and `GET /api/incidents/{id}/analysis`.
   - Restores the input form and any stored results.
   - If results are `null` because the revision changed, explains that the analysis is outdated and offers re-analysis.
   - Keeps the selected incident after refresh where reasonable.

6. **Re-analyze after edit**
   - Editing input after saving must not silently mutate the stored incident.
   - Saving edited input creates a new incident or clearly explains the chosen behaviour.
   - The original incident must remain intact.

7. **Revision invalidation**
   - After evidence or source changes, the stored results for the old revision must not be shown as current.
   - The UI must reflect the Java API behaviour instead of caching stale results.

8. **Navigation**
   - Overview, Statistics, Hypotheses/Predictions, and Analyze incident links must work.
   - Active nav state must match the current page.
   - Browser back/forward must not leave the page in an inconsistent state.
   - No `href="#"` dead links.

### P1 — supporting controls

1. **Search and filters** — work on the visible collection; show an empty state; preserve accessibility.
2. **Watchlist** — local persistence is acceptable if clearly local; the count and empty state must update immediately.
3. **Export** — export exactly what is currently displayed; include a timestamp and a clear “illustrative/local” note when applicable.
4. **Methodology / help dialogs** — open, close, focus correctly, close on backdrop click and Escape, return focus to the trigger.
5. **Scenario selection / new investigation** — either open the connected analysis workflow with the sample, or clearly remain a local illustrative scenario. Do not mix the two silently.
6. **Readiness indicator** — show `live`, `mock`, unavailable, and unknown/mixed modes accurately.
7. **Dynamic controls** — every button rendered by JavaScript must have a delegated handler or a stable per-render handler.

### P2 — decorative or unsupported controls

If a control has no meaningful behaviour in the current product:

- remove it, or
- disable it with a visible explanation, or
- implement a clearly local behaviour.

Do not leave a clickable control that appears functional but does nothing.

## Backend rules

- Prefer existing endpoints. Inspect the controllers before adding anything.
- If a required capability is missing, add the smallest correct Java endpoint/service:
  - validate input;
  - use the existing Redis repository and revision model;
  - preserve evidence/source IDs;
  - return the existing error format with `code`, `message`, `details`, `requestId`;
  - add Java tests.
- Keep the `{"data": {...}}` request envelope.
- Keep stored results per revision and invalidate them when input changes.
- Do not move diagnosis or statistics logic into Java.
- Do not modify `scripts/prediction.py` or `scripts/statistics.py` unless a frontend requirement genuinely needs a contract change. If you do, coordinate the change and update tests/docs.
- Never return a successful response with invented evidence IDs or unknown references.

## Frontend rules

- Use the existing fetch/request helper style. Do not create a second HTTP layer.
- Disable controls while a request is in progress; restore them in `finally`.
- Show server error messages, including `requestId` when present.
- Clear old results before rendering a new analysis.
- Keep state per incident; do not let one incident’s results leak into another.
- Use event delegation for dynamically rendered controls.
- Avoid inline `onclick` for new code; use `addEventListener`.
- Avoid global variables; keep the existing IIFE/module pattern.
- Preserve keyboard access and visible focus.
- Do not hide errors only in the console.

## Testing and verification

Add or update tests for every behaviour you implement.

Minimum verification:

```bash
# Java
mvn -B -ntp test

# Python
cd services/python-analytics
uv run --locked python -m unittest discover -s tests

# JavaScript checks, if the repository provides them
cd /home/cracked/HACKATHON-2026-PM
node scripts/qa-ui.cjs

# Full stack
ANALYTICS_MODE=live docker compose up -d --build
python3 scripts/regression_diagnosis.py
```

Manual acceptance flow:

1. Open `/`.
2. Use every visible control; nothing dead.
3. Navigate to `/predictions`.
4. Load the VIP churn sample.
5. Save and analyze.
6. Confirm computed statistics and the gateway root cause.
7. Reload the saved incident; confirm results return.
8. Edit the input; confirm the old incident is preserved.
9. Add evidence through the API; reload; confirm old results are marked outdated.
10. Switch to mock and verify the UI labels canned results honestly.
11. Check browser console: no unhandled errors.

If Docker is unavailable, report exactly which checks could not run. Do not claim a full-stack pass without running it.

## Definition of done

- `docs/FRONTEND_WIRING.md` contains a complete inventory with no “unknown” rows.
- Every P0 control works end to end.
- Every P1 control has a defined, working behaviour.
- Every P2 control is removed, disabled with an explanation, or explicitly local.
- No dead buttons and no `href="#"` navigation.
- No fake success messages.
- No stale results after revision changes.
- No direct browser-to-Python calls.
- No new console errors.
- Java, Python and JavaScript checks pass.
- Docker regression check passes in live mode.
- README or relevant docs mention any new user-visible behaviour.
- Final report lists changed files, commands run, results, assumptions and remaining risks.

## Final report format

Return:

1. **Inventory summary** — counts by page and status.
2. **What changed** — grouped by P0/P1/P2.
3. **Backend changes** — endpoints, validation, persistence, tests.
4. **Frontend changes** — handlers, states, errors, accessibility.
5. **Verification** — exact commands and results.
6. **Assumptions** — anything inferred from docs or existing behaviour.
7. **Remaining risks** — anything not verified, especially Docker/browser checks.

Do not stop after producing the plan. Implement the work, run the checks, and report the result.
