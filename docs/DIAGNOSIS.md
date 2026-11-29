> Current routing, caching and optional inference are described in [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md) and [INFERENCE_MODES_EN.md](INFERENCE_MODES_EN.md). The generic-engine details below remain applicable.

# Diagnosis Logic (`/v1/predictions`)

> Current finance workflow and computed statistics: [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md).

Owner: Yehor (diagnosis). AI integration: Anton.

This document describes the implemented behaviour of
`services/python-analytics/scripts/prediction.py`. The shared result contract is
version 0.1. The evidence-only engine emits the core fields (`status`,
`rootCause`, `hypotheses`, `explanation`) together with hypothesis `score`,
`verdict`, rationale and rejection details, an evidence chain and uncertainty.
A completed evidence-only diagnosis also sets `rootCauseHypothesisId` and
heuristic `confidence`; an insufficient-data result leaves those two fields
and `rootCause` null. These fields already exist in the Java models and JSON
Schemas. Requests whose source records carry recognised finance event semantics
use the separate rules in `scripts/finance.py`; those rules populate status,
root cause, hypotheses and the evidence chain, but not per-hypothesis scores or
verdicts. Optional ML can replace only the winning `confidence` when the `ml`
extra is installed; the default dependency set keeps the rule confidence.

`POST /api/predictions` on Java forwards to `POST /v1/predictions` on Python.
In `ANALYTICS_MODE=live` both the deterministic diagnosis engine and the
statistics script run; statistics returns evidence-linked observations, source
summaries and a timeline. `ANALYTICS_MODE=mock` is an optional demo mode that
returns labelled fixtures instead of running the engine. Docker Compose and
`.env.example` default to `live`; an existing local `.env` can override the
mode, so check `/api/health/ready` before a demo.

## Domain routing

`prediction.run` does not send every request with `sources` to the finance
matcher. `is_finance_input` looks for supported finance event semantics
(`type=account_closed`, `type=card_payment`, `template=payment_declined`,
`component=payment-gateway`, or `topic=better_rate_elsewhere`). When they are
present, `scripts.finance.run` answers with its event-matching rules. Otherwise
the source records are converted to evidence with their original IDs and passed
to the generic IT-operations engine, and the result adds an explicit
routing-scope caveat to `uncertainty`. Records whose semantics match neither
engine still require a domain adapter; they are not silently treated as finance
data. See [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md) for the finance schema and
its limits.

## Tabular dataset mode

Requests whose source description starts with `dataset:` come from the local
dataset catalog (`services/python-analytics/analytics_service/dataset_catalog.py`):

- `GET /v1/datasets` lists CSV, JSON and parquet files found in
  `analytics_service/datasets/` (overridable with `ANALYTICS_DATASETS_DIR`);
- `POST /v1/datasets/request` accepts
  `{dataset, limit?, target?, targetKind?, incidentId?}` and returns the normal
  `AnalysisRequest` envelope;
- Java proxies both at `GET /api/datasets` and `POST /api/datasets/request`.

The adapter selects a deterministic content-hash sample (default 300 rows,
maximum 1000, serialized request ≤ 900 KB). A categorical outcome is sampled
with class coverage (at least five rows per retained class when the budget
allows); reordering rows does not change the selection. Original column values
stay as scalar source-record fields, reserved contract fields are preserved
under `column__<name>`, and a UTC timestamp is derived only when the table has
no usable date column. The sample is recorded in `source.description`
(`dataset:<id>;rows=<sample>/<total>;target=<column>;timestamp=<column|synthetic>;target_kind=<numeric|categorical>;sampling=content_hash_stratified`).
The identifier is always URL-quoted; if a field value contains `;`, `=` or `%`,
every field value is URL-quoted and `encoding=url` is appended so the metadata
decodes unambiguously. `targetKind` overrides outcome-type inference for rounded
numeric measures or integer class codes; requested outcome names are matched
ignoring case and surrounding whitespace. Only files discovered in the catalog
directory can be read; the browser cannot supply a path. Synthetic or invalid
timestamps are transport placeholders: statistics suppresses the timeline and
temporal-change claims for them.

`scripts/dataset_diagnosis.py` compares the chosen outcome column with the other
columns and ranks measured associations:

- point-biserial/Pearson `r` when the measured side is an integer count or
  code, including a binary outcome with an integer feature;
- Spearman rank correlation `rho` when a continuous numeric measurement is
  paired with a continuous or binary outcome. Continuous measurement pairs are
  rank-transformed first, so a few corrupt or extreme rows reduce the
  coefficient gracefully instead of cancelling a real association; counts,
  class codes and group indexes keep the untransformed kernel because their
  ranks are not measurements;
- bias-corrected Cramér's V for categorical pairs;
- correlation ratio η when one side is categorical and the other numeric;
  η uses average ranks for a continuous numeric side (`eta(rank)`);
- effect-size floor 0.20 to list a candidate; a leader needs at least 0.30, at
  least 30 usable unique rows, a family-wise permutation p ≤ 0.05 (499 shared
  permutations) and a win in at least 60 of 100 within-sample bootstrap
  resamples. Redundant encodings of the same grouping (for example `country`,
  `country_code` and `country_iso2`) count as one candidate, so they cannot
  create a false tie. A genuinely different column remains a rival in the
  stability check and, if it performs equally well, still leaves the result
  open;
- identifier-like, entity/timestamp and high-cardinality text columns, plus
  arithmetic row sequences, are not ranked as drivers. Near-perfect
  associations are retained with an explicit leakage warning, not silently
  treated as independent drivers.

A completed dataset result names the strongest association, its effect size and
the sampled row count, and states that this is an observational association, not
proof of causation. Scores are absolute effect sizes and permutation p values are
randomization checks, not predictive accuracy, so a dataset result deliberately
returns **no calibrated `confidence`** (`confidence` is null). If no candidate
clears the effect, family-wise and stability checks, or no outcome column
exists, the result stays `insufficient_data`; without an outcome the engine
reports interquartile anomalies from statistics instead of inventing a cause.
The generic IT-operation families are not applied to dataset mode. Details and
interpretation limits: [DATASET_PROFILING.md](DATASET_PROFILING.md).

Limits: the sample is deterministic and bounded. The active catalog contains 27
CSV tables and one JSON table; 12 earlier files (including the only parquet) were
curated out of the default demo, with reasons in
[DATASET_CURATION_SK.md](DATASET_CURATION_SK.md). JSON must be a non-empty flat
array of named scalar records, at most 8 MiB and 100,000 rows; nested values,
empty arrays and non-finite numbers are rejected and labelled unsupported. The
source archive keeps the active catalog so it works after unpacking; provenance
and licence for the third-party tables remain unrecorded, so they are not a
public benchmark and must not be redistributed without verification. Parquet is
unsupported because the runtime has no parquet engine.

## What the engine does

1. **Extracts signals from each evidence observation.** Evidence is split into
   clauses and classified into generic IT Ops failure families:
   `traffic`, `configuration`, `dependency`, `resource`, `network`, `data`.
   Negated or opposite-direction clauses (`no change`, `remained stable`,
   `rolled back`, `traffic dropped`) become contradicting evidence. Unrelated
   records (for example a successful nightly backup) are classified as noise and
   are never referenced in hypotheses.
2. **Builds a comparison set.** The initial obvious explanation is derived from
   the symptom text (a generic latency symptom starts as `traffic`). All families
   mentioned by evidence are added, plus at least one alternative. The obvious
   explanation is not discarded automatically.
3. **Orders events.** The earliest timestamped impact observation is the event
   order anchor. A cause hypothesis is only strong when at least one supporting
   observation is recorded at or before that anchor. A cause recorded only after
   the impact is described as correlation, not causation.
4. **Scores evidence balances.** Exact ingest duplicates — the same source,
   timestamp and observation text — are collapsed to one record before scoring,
   so a copied row cannot create a support lead or a false contradiction. The
   same observation from a different source is still independent corroboration.
   A hypothesis is `sufficient` only when all of
   the following hold:
   - at least 2 supporting evidence items;
   - at least 2 independent sources;
   - supporting evidence leads contradicting evidence by at least 2 items;
   - at least one supporting item precedes the first impact.

   These are conservative deterministic rules, not a probability. Each
   hypothesis also reports a `score` (support, independence, purity, precedence
   and a small statistical bonus, weighted and capped at 1.0) and a `verdict`:
   `confirmed` when it is sufficient, `rejected` when contradiction outweighs
   support (with a `rejectionReason`), otherwise `open`.
5. **Chooses a result.** If exactly one hypothesis is sufficient, the status is
   `completed`, `rootCause` is that hypothesis title, `rootCauseHypothesisId` is
   `H1`, and `confidence` is the winning score discounted for co-movement and
   unresolved contradiction, clamped to `[0.05, 0.85]`. If no hypothesis is
   sufficient, or two hypotheses have an equal balance, the status is
   `insufficient_data`, `rootCause` and `confidence` are `null`, and every
   hypothesis stays `open`.
6. **Explains.** The explanation names the concrete evidence IDs, their sources
   and timestamps, the first impact anchor, the strongest alternative, the
   missing information, and the limitation that temporal correlation does not
   prove causation. `evidenceChain` lists the same facts chronologically and
   `uncertainty` names what still limits the conclusion.

## Output guarantees

- Every ID in `supportingEvidenceIds` and `contradictingEvidenceIds` exists in
  the request; `validate_result` rejects the whole result otherwise.
- The same evidence ID cannot appear as both support and contradiction in one
  hypothesis; exact duplicates are cited at most once.
- Hypothesis IDs are unique (`H1…Hn`).
- A `completed` result always has a `rootCause` equal to one of its hypothesis
  titles. An `insufficient_data` result never has a `rootCause`.
- `incidentId` is echoed from the request, not invented.
- Statistical observations and AI reviews can only add existing evidence IDs;
  they cannot create facts or bypass validation. A hypothesis may only cite
  evidence, so an observation that cites source-record IDs still moves the
  score, the rationale and the evidence chain without becoming a citation.
- `verdict` and `score` are always populated; `confidence` is populated only
  for `completed` results and is never a fitted probability.

## Integration points

### Fixed operation dispatch

`analytics_service/service.py::ScriptService.run` dispatches only the two enum
operations. HTTP input cannot select a script path or command:

- `Operation.STATISTICS` → `scripts.statistics.run(data)`;
- `Operation.PREDICTION` → `scripts.prediction.run(data, observations=...)`.

### Statistics (Anton)

`ScriptService` calls `statistics.run(data)` and passes the resulting
`observations` to `prediction.run`. Each observation is reduced to the fact it
actually states, and used only where it can honestly support a conclusion:

- `temporal_order`, `anomaly`, `lag` and `group_difference` compare a measured
  `value` against a `baseline`. The direction comes from those numbers, not from
  the prose: a rise in a usage metric supports the failure mode that owns it, a
  fall contradicts it, and an `anomaly` counts as a rise.
- Correlation (`metric` containing `~`) is co-movement only. It is cited in the
  rationale and the evidence chain, it appears in `uncertainty`, and it lowers
  `confidence`. It never counts towards the support threshold.
- Descriptive summaries and `data_quality` notes are reference material. A data
  quality note becomes an uncertainty caveat and is never cited as support.

Because statistics may cite source-record IDs rather than evidence IDs, an
observation can contribute to the score and the explanation without being
citable in `supportingEvidenceIds`. No observation ever makes a single-source
hypothesis sufficient. If statistics is temporarily unavailable or fails,
diagnosis still runs without observations.

`analytics_service/service.py` imports the statistics and prediction modules
directly. When statistical enrichment raises a runtime error, diagnosis logs
the failure and continues without observations. A direct statistics request
still reports its own error; it is not treated as a successful empty analysis.

### AI review (Anton)

`prediction.run` accepts an optional `ai_review` callback:

```python
def ai_review(data, hypothesis_keys):
    # hypothesis_keys is e.g. ("traffic", "configuration", ...)
    return {
        "configuration": {
            "supportingEvidenceIds": ["E2"],
            "contradictingEvidenceIds": [],
            "missingInformation": ["A rollback test"],
        }
    }
```

Rules for the integration:

- return only hypothesis keys supplied in `hypothesis_keys`;
- return only evidence IDs that exist in `data.evidence`;
- unknown keys/IDs and malformed values are logged and ignored;
- an exception or timeout in the callback is logged and the deterministic result
  is kept; AI is optional enrichment, not the decision-maker;
- AI cannot change hypothesis titles, remove base evidence, invent a root cause,
  or bypass `validate_result`.

`tests/test_prediction.py::AiReviewHookTest` contains a fake reviewer used only
as a test substitute; the default demo does not call a provider; optional Groq explanations are opt-in with timeout/fallback.

## Java integration (Maksim / Yehor; integration lead: Vlad)

`IncidentService` loads an incident with only `{"data":{"incidentId":"..."}}`,
sends the stored title, initial hypothesis, symptoms, evidence and sources
through `AnalyticsGateway`, validates the result with
`AnalysisResultValidator`, then stores it per revision
(`analysis:{id}:{revision}:diagnosis`). Adding evidence or a source increments
`revision`, so earlier results are no longer returned by
`GET /api/incidents/{id}/analysis`.

A stored-incident request may also carry `mockCase` (`hidden_cause`,
`initial_confirmed`, `insufficient_data`). Java forwards the stored incident with
that case to Python; the labelled demo result is returned but is not saved, so a
demo never replaces a calculated result.

`AnalysisResultValidator` rejects an upstream result with
`502 ANALYTICS_INVALID_RESULT` when it:

- references unknown evidence IDs;
- reports a completed diagnosis without a matching hypothesis title or
  `rootCauseHypothesisId`;
- names a root cause for `insufficient_data`;
- repeats hypothesis IDs or lists evidence as both support and contradiction;
- echoes a different `incidentId`.

## Running the checks

From the repository root:

```bash
mvn test
```

From `services/python-analytics`:

```bash
uv run --locked python -m unittest discover -s tests -v
```

The diagnosis scenarios cover a hidden cause confirmed by multiple sources, a
correct obvious hypothesis, insufficient evidence, contradictory evidence, noise,
duplicate records, non-existent evidence IDs, event order, statistical
observation linking and the optional AI hook. `DuplicateEvidenceTest` pins the
deduplication rules: an exact copy cannot create a support lead, while the same
text from a second source still counts as independent corroboration.
`StatisticalFactTest` pins the statistical contract: a falling metric contradicts
its failure mode, a correlation alone never completes a diagnosis, and a
data-quality note becomes a caveat instead of support.

The frozen synthetic benchmark can be checked without starting the stack:

```bash
uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --check
```

It currently reports 24/24 exact root-cause matches with full inputs and 8/24
with symptoms only; see [BENCHMARK_EN.md](BENCHMARK_EN.md). This is synthetic
regression accuracy, not independent held-out or public-data accuracy.

## Limitations

- Signal extraction is keyword-based (English plus basic Slovak terms). It is
  intentionally transparent for the hackathon prototype, not a general NLP model.
- The scoring thresholds are engineering heuristics. The API does not expose a
  probability and the explanation explicitly avoids claiming statistical
  confidence.
- Free-text explanations are deterministic and can only reference evidence that
  was actually supplied.
- Duplicate detection is exact: the same source, timestamp and observation text.
  Paraphrased or near-duplicate rows are not merged and may still over-count.

### Noise, equivalent categories and unresolved profiles

Numeric measurements paired with binary outcomes use a rank correlation, and
categorical/numeric associations use eta on the numeric quantity's average
ranks when that quantity is continuous (`eta(rank)`). This reduces the influence
of isolated extreme magnitudes. The observed statistic, shared permutations and
bootstrap resamples all use the same transformation. Counts/codes are not
silently described as continuous measurements. Effect sizes for rank eta apply
to ranks, not to variance in the original measurement units. Thresholds and
family-wise randomization checks remain active; unrelated noise must not be
promoted to a confirmed conclusion.

Equivalent categorical encodings use first-occurrence partition codes plus row
identities. Alphabetical renaming does not change their identity; different
missing-value masks and distinct numeric features remain separate candidates.
Numeric outcomes pooled across explicit unit/measure columns carry a visible
mixed-scale warning; compare records within one scale before interpreting a
substantive driver. Unresolved profiles show their explanation expanded in the
UI, including the measured candidates or the concrete reason for insufficient
information. Stored snapshots retain their original result until re-analysis.

Reference for rank correlation and permutation testing:
[SciPy spearmanr documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html).

Verification for the 2026-11-29 noise correction: six targeted regression tests
cover renamed partitions, binary and categorical signals with extreme numeric
outliers, distinct continuous rivals, independent-noise negative controls and
the mixed-unit regression fixture. The browser regression
`scripts/browser_dataset_conclusions.cjs` checks the mixed-unit explanation and
an expanded explanation for independent noise against a dedicated QA stack.

### Additional relationships across dataset columns

For dataset sources, statistics searches every eligible within-source column
pair, independently of the selected outcome. Exact categorical aliases share a
single discovery candidate. Numeric pairs use Spearman rho; mixed pairs use
eta on numeric ranks; categorical pairs use bias-corrected Cramer's V. Missing
cells are excluded pairwise and never imputed for these tests. Repeated full
rows cannot create additional sample support.

Each source is split deterministically into disjoint discovery/confirmation
rows. Discovery needs at least 30 usable pairs, effect size 0.30 and usable
category counts. The shortlist contains at most 20 pairs: a disjoint-pair pass
first covers separate features, then a limit of three pairs per column prevents
one hub from filling the display. Confirmation requires another 30 usable
pairs, effect size 0.30, the same numeric direction and 499 permutation checks.
Holm correction covers every shortlisted pair, including failed confirmation
tests. At least 60 unique rows are consequently needed; small samples can
still show descriptive statistics and the existing outcome profile.

The new `P` observations cite confirmation rows. The UI opens a separate
**Relationships between columns** section. A bounded selection also reaches
the optional LLM explanation, explicitly as contextual relationships. They do
not change the rule-selected outcome, establish causation, control confounding
or validate a prediction model. A category such as colour is neither arbitrarily
banned nor automatically treated as a cause of income. As with the existing
permutation tests, rows must be exchangeable/independent; repeated entities and
time-dependent records require task-specific validation. Legacy small incident
and evidence-only correlations retain their current behaviour.

Reference: [statsmodels multiple-testing methods](https://www.statsmodels.org/stable/generated/statsmodels.stats.multitest.multipletests.html).

Verification on 2026-11-29: 148 Python tests (one optional sklearn test skipped),
three optional SDK/ML tests, 57 UI checks, 60 end-to-end checks and 24 frozen
full-input benchmark cases. Browser checks confirm two independent numeric
pairs, rejection of unrelated random colour, Redis persistence, and no mobile
horizontal overflow. Full financial statistics (86 columns, 300-row sample)
completed through Java in about 1.8 seconds on the test machine. One benchmark
request returned 503 during simultaneous browser/benchmark runs; the separate
benchmark passed. This is not a concurrency/load certification.

### Explanatory candidates versus calendar and outcome fields

Calendar coordinates (`year`, `month`, incident/event dates and their explicit
calendar variants) remain in input, descriptive summaries and timelines, but
are excluded from default explanatory hypotheses and the additional pairwise
shortlist. This does not exclude semantic measurements such as `model_year`,
`years_of_experience` or `age`.

For a named binary flag, a same-concept count that exactly reproduces that flag
as `count > 0` across at least five comparable rows is labelled outcome-linked,
not explanatory. For example, the archived aviation regression fixture has
`is_fatal == (fatalities > 0)`. Recorded severity labels containing fatal
outcomes are also explicitly labelled as outcome-linked for this target.
Arbitrary correlated or perfect proxy columns are not silently blacklisted;
this rule uses the field's meaning plus the observed definition consistency.
Known current fatality counts remain outcome-linked even when noisy labels
disagree; those disagreements are reported instead of promoting the count to
a driver.
It is not a universal detector of target leakage or causal relevance.

The aviation fixture contains 40 incident records: 29 fatal and 11 non-fatal.
It replays the schema of a catalog table that was curated out of the active demo,
so its provenance remains unrecorded. The UI shows that factual sample summary
and the field-role interpretation. Those counts are not a fatality probability
per flight. If no independent
attribute clears the existing checks, the analyzer states that directly rather
than promoting calendar time, outcome definitions or anomaly placeholders.
Selected outcome metadata may exclude its definition-linked columns from the
additional pair search, but does not otherwise anchor that search to one
selected feature. Saved snapshots retain their old results until re-analysis.

The optional wording provider is instructed to respect the same field-role
exclusions. Verification: 155 Python tests (one optional sklearn test skipped),
three SDK/ML tests, 60 UI checks, 60 end-to-end checks and 24 frozen benchmark
cases. The browser regression `scripts/browser_feature_roles.cjs` replays the
archived aviation fixture and checks its counts, absent circular hypotheses,
visible field interpretation, original columns and mobile layout. The earlier
independent-pair browser test still passes.

### Small datasets

Small tables no longer fail solely because they have fewer than 30/60 rows.
The runtime still uses only its existing NumPy/Pandas dependencies.

- **1–4 usable distinct rows:** counts and descriptive statistics; no inferred relationship.
- **5–29 usable rows:** preliminary focused associations. A 2×2 categorical
  table uses a two-sided fixed-margin Fisher exact test. Other pairs use an
  exact pairing permutation distribution through seven rows, then 1,999
  deterministic Monte Carlo permutations with the conservative +1 correction.
- **30–59 rows:** established focused checks remain available. Sparse outcome
  groups with at least two records can fall back to the preliminary exact/test
  mode. Additional column pairs use full-sample preliminary checks instead of
  splitting away most of the data.
- **60+ rows:** additional pairs retain disjoint discovery/confirmation testing.

Every small pair needs five complete unique rows and at least two records per
category. Numeric measures use ranks; category counts use the appropriate
categorical statistic. Holm correction includes every eligible tested pair,
not only the selected/displayed pairs. Only effects clearing both the effect
floor and adjusted p ≤ 0.05 are displayed as preliminary findings. Small-sample
focused findings remain open, without a selected root cause or calibrated
confidence. `E` observations are visibly separate from independently checked
`P` observations and their wording never claims held-out replication.

Duplicates, missing values, constants, calendar fields and outcome definitions
retain their protections. Named flag/count definition checks can use five
comparable rows and describe the relationship in those rows only. A small
sample does not establish a causal explanation or predictive performance;
independent observations/exchangeability remain assumptions of the tests.

References: [Fisher exact test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.fisher_exact.html),
[pairing permutation tests](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.permutation_test.html).

The standalone `read_dataset` CSV loader now accepts one usable row by default,
preserves constant columns in small/descriptive tables, and reports
`analysis_mode` plus a sample warning. Callers requiring a fixed ingestion
minimum can pass `min_rows=30` (or another positive integer). Ingestion success
is separate from permission to infer a relationship.

Verification for small-sample support: 171 Python tests (one optional sklearn
test skipped), five optional SDK/reference tests, 63 UI checks, 60 end-to-end
checks and 24 frozen full-input benchmark cases passed. Fisher p-values for
sparse/balanced tables and exact numerical pairing p-values match SciPy.
The new browser test `scripts/browser_small_samples.cjs` exercises 3, 5 and 40
rows, Redis persistence, explicit preliminary wording and mobile layout. The
existing aviation role exclusions and independent-pair browser regressions
also passed. No extra dependency was added to the default runtime.
