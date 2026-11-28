> **Historical inventory.** Status labels below are from the original frontend audit. Current behavior and verification are in [FRONTEND_WIRING_REPORT.md](FRONTEND_WIRING_REPORT.md).

# Frontend control inventory and wiring assumptions

Audit of the rendered pages and their current JavaScript as of 2026-11-28. `/statistics` and `/predictions` both render `analysis.html`; the overview is the illustrative local dashboard in `index.html`. The homepage also contains a connected incident editor. Selectors below refer to stable IDs/data attributes/classes, not generated CSS positions.

## Inventory

The audit records 41 page/selector rows: 30 on `/`, 6 on `/statistics` and 5 on `/predictions`. Baseline status: 20 work as expected, 12 are partial, 7 are broken, and 2 rows inherit the status of the shared connected editor controls documented above.

| Page | Selector | Label | Control type | Current handler | Expected behaviour | Backend endpoint | Current status | Priority |
|---|---|---|---|---|---|---|---|---|
| `/` | `.brand` | signal&sense | link | navigation by browser | Return to overview | local navigation `/` | works | P0 |
| `/` | `[data-nav="overview"]` | Overview | button | inline `navigate` | Show overview and set active nav | local UI only | works | P0 |
| `/` | `[data-nav="investigations"]`, `#overview-view [data-nav]` | Investigations / Browse investigations | button | inline `navigate` | Show/filter illustrative investigations | local UI only | works | P1 |
| `/` | `[data-nav="sources"]` | Data sources | button | inline `navigate` | Show labelled synthetic source catalogue | local UI only | works | P2 |
| `/` | `[data-nav="watchlist"]` | Watchlist | button | inline `navigate` | Show locally saved illustrative cases | local UI only | partial: session-only | P1 |
| `/` | `[data-nav="statistics"]` | Statistics | button | inline `navigate` | Open connected statistics page | local navigation `/statistics` | broken: local pseudo-page | P0 |
| `/` | `[data-nav="predictions"]` | Predictions | button | inline `navigate` | Open connected hypothesis page | local navigation `/predictions` | broken: local pseudo-page | P0 |
| `/` | `[data-nav="incident-analysis"]` | Analyze incident | button | inline `navigate` | Open connected incident workflow | local navigation `/predictions` | broken: hash-only pseudo-page | P0 |
| `/` | `#sidebar-method`, `#help`, `#score-info` | Our methodology / ? / View scoring method | button | inline modal handlers | Open accessible methodology/help dialog | local UI only | partial: focus handling incomplete | P1 |
| `/` | `.mode-control [data-mode="demo"]`, `[data-mode="api"]` | Demo / Connected | button | delegated document click | Keep local demo selected or route to connected incident workflow | local UI only / `/predictions` | works, but active state and route distinction need tightening | P1 |
| `/` | `#new-investigation` | Explore illustrative scenarios | button | inline dialog handler | Offer local illustrative scenarios and open a selected one | local UI only | works; disclosure says local | P1 |
| `/` | `#search` | Search investigations | search input | inline `renderCards` | Filter visible cards; expose empty state | local UI only | works | P1 |
| `/` | `#sector` | All sectors | select | inline `renderCards` | Filter visible cards by sector | local UI only | works | P1 |
| `/` | `#case-cards [data-case]` | Generated case cards | button | delegated document click | Select the case and refresh visible panels | local UI only | works | P1 |
| `/` | `#export` | Export brief | button | inline click handler | Download exactly the currently displayed illustrative brief, with timestamp/disclosure | local UI only | partial: fixed wording and no timestamp | P1 |
| `/` | `#graph [data-mode]` | Map / Timeline | button | delegated document click | Switch local connection visualization and pressed state | local UI only | works | P1 |
| `/` | `#evidence-list [data-filter]` | All evidence / Supporting / Challenging | button | delegated document click | Filter visible evidence rows and pressed state | local UI only | works | P1 |
| `/` | `#save-case` | ☆ / Save current investigation | button | inline click handler | Toggle local watchlist and update count/state | local UI only | partial: not persisted; no pressed state | P1 |
| `/` | `#evidence-list [data-record]` | Include this record | checkbox | delegated change handler | Exclude/include local evidence in current illustrative calculations | local UI only | works | P1 |
| `/` | `#noise-filter` | Filter unreliable signals | switch checkbox | inline change handler | Enable/disable local reliability threshold | local UI only | works | P1 |
| `/` | `#reliability` | Minimum reliability | range input | inline input handler | Recompute displayed local statistics and explanation | local UI only | works | P1 |
| `/` | `#dialog .close-dialog`, backdrop, Escape | Close dialog / backdrop | dialog actions | inline close/click; native Escape | Close and return focus to opener | local UI only | partial: opener focus not restored | P1 |
| `/` | `#dialog [data-start]` | Scenario options | generated button | delegated dialog click | Open selected illustrative scenario | local UI only | works; local scenario explicitly disclosed | P1 |
| `/` | `#sample` | Load VIP churn sample | button | `analysis.js` | Fetch synthetic sample; confirm before replacing dirty input | `GET /api/samples/vip-churn` | partial: dirty input replaced silently | P0 |
| `/` | `#file` | Import JSON / CSV | file input | `analysis.js` | Enforce local file cap, import through Java and show server validation errors | `POST /api/imports` | partial: prior input replaced silently; error lacks details/requestId | P0 |
| `/` | `#incident` | Saved incidents | select | populated from API | Select a persisted incident | `GET /api/incidents` | works | P0 |
| `/` | `#load` | Load | button | `analysis.js` | Restore saved incident and current-revision saved results; flag missing/outdated analysis | `GET /api/incidents/{id}`, `GET /api/incidents/{id}/analysis` | partial: null results not explained; selection not auto-loaded | P0 |
| `/` | `#title`, `#symptoms`, `#hypothesis`, `#payload` | Incident fields / Review or edit input records | input/textarea/details | input listener | Edit draft; invalidate visible analysis; preserve saved revision and explain new-incident save | local UI only | partial: payload can conflict with editor fields | P0 |
| `/` | `#save` | Save incident / Save as new incident | button | `analysis.js` | Persist a new immutable incident and show ID/revision; update list | `POST /api/incidents`, then `GET /api/incidents` | partial: error outcomes hidden to generic notice, refresh failure masks successful save | P0 |
| `/` | `#analyze` | Save & analyze | button | `analysis.js` | Save first, clear prior results, run statistics and predictions independently, label modes and partial success | `POST /api/incidents`, `POST /api/statistics`, `POST /api/predictions` | partial: mixed mode message is not precise; stale revision race not reconciled | P0 |
| `/statistics` | `.bar .brand` | signal&sense | link | browser navigation | Return to overview | `/` | works | P0 |
| `/statistics` | `.bar nav a:nth-child(1)` | Overview | link | browser navigation | Return to overview | `/` | works | P0 |
| `/statistics` | `.bar nav a:nth-child(2)` | Statistics | link | hash to overview | Open connected statistics workflow | `/statistics` | broken: route goes to overview hash | P0 |
| `/statistics` | `.bar nav a:nth-child(3)` | Predictions | link | hash to overview | Open connected hypothesis workflow | `/predictions` | broken: route goes to overview hash | P0 |
| `/statistics` | `#service-state` | Checking services… | readiness status | `analysis.js` startup task | Report live/mock/unavailable/unknown accurately | `GET /api/health/ready` | partial: unavailable text omits component and mode detail | P1 |
| `/statistics` | `#sample`, `#file`, `#incident`, `#load`, `#title`, `#symptoms`, `#hypothesis`, `#payload`, `#save`, `#analyze` | Connected incident editor | controls | same `analysis.js` handlers as `/` | Same P0 connected workflow as overview editor | endpoints above | same statuses as `/` editor | P0 |
| `/predictions` | `.bar .brand` | signal&sense | link | browser navigation | Return to overview | `/` | works | P0 |
| `/predictions` | `.bar nav a:nth-child(1)` | Overview | link | browser navigation | Return to overview | `/` | works | P0 |
| `/predictions` | `.bar nav a:nth-child(2)` | Statistics | link | hash to overview | Open connected statistics workflow | `/statistics` | broken: route goes to overview hash | P0 |
| `/predictions` | `.bar nav a:nth-child(3)` | Predictions | link | hash to overview | Open connected hypothesis workflow | `/predictions` | broken: route goes to overview hash | P0 |
| `/predictions` | connected editor selectors listed for `/statistics` | Connected incident editor | controls | same `analysis.js` handlers | Same P0 connected workflow; title/active nav reflects route | endpoints above | same statuses as `/statistics` | P0 |

## Assumptions and implementation plan

- The connected incident page is canonical for saved analysis. Homepage scenario cards, source catalogue, filters and scoring controls remain explicitly illustrative/local; the new-investigation dialog must say that selecting a card opens the local scenario. The connected **Analyze incident** control routes to `/predictions`.
- Editing a loaded incident creates a new incident on save. Stored incidents and their old revisions are immutable through this editor. The existing API increments revisions for evidence/source append operations and returns `null` when current-revision results are absent.
- P0: correct route/navigation semantics and active state; guard dirty drafts before sample/import/load; make save/create and save-then-analyze outcomes explicit; restore the last selected saved incident and accurately explain absent current-revision results; preserve input/results isolation; report request IDs and validation detail; prevent editing payload from being overwritten by input controls.
- P1: make readiness/mode truthful per service; persist the local watchlist, count and pressed state; timestamp exports based on visible filters; complete dialog focus/backdrop/Escape behaviour; make dynamic controls accessible and keep search/filter empty states.
- P2: retain local scenario/source catalogue as labelled illustrative features; remove or disable controls that imply unsupported backend behavior; ensure all navigation is a real route or a working local view and remove dead `#` links.

No unknown control rows were found in rendered templates or dynamic homepage rendering. The button-like file labels and native `<details>` summary are included in their associated controls above. Buttons and cards generated at runtime are included as dynamic controls. `templates/fragments/sidebar.html` is an unused fragment: `PageController` renders the sidebar embedded in `index.html` and does not include this partial, so its duplicate static links are not part of the rendered pages.
