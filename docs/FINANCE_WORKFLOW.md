# Computed finance workflow

Run `python scripts/start_demo.py`, open `/predictions`, load the synthetic VIP churn sample and choose **Save & analyze**. Java stores the incident in Redis, expands the stored inputs, calls Python and saves validated results under the incident revision. Adding evidence/sources increments the revision and hides older results. The root page now offers a prominent **Analyze incident** link; the overview below it remains explicitly illustrative.

## Actual computations

`scripts/statistics.py::run` computes typed observations, data quality, source summaries and a timeline directly. It does not delegate to the removed observations.py. Descriptive statistics, missing data, content duplicates, imputation notes, anomalies, temporal changes and correlation observations are covered by Python tests. Correlation/anomaly observations do not establish causation or calibrated probability. Duplicate IDs remain invalid contract input.

`scripts/prediction.py::is_finance_input` recognizes the supported finance event semantics. Matching inputs use finance.py. Other source tables are converted to generic evidence with original record IDs and source IDs, so they reach the generic IT-operations engine. Unsupported semantics are explained in uncertainty; arbitrary domains are not promised.

Finance hypotheses compare (1) maintenance → declined card payment → delivered notification → account closure within 24 hours and (2) a prior competitor rate increase → matching CRM reason → account closure. A candidate needs two distinct clients and two independent source IDs. Exactly one sufficient candidate wins; none or two competing sufficient candidates produce insufficient_data. Missing, late and undelivered notifications cannot complete the gateway chain. Initial hypotheses remain visible and late rate record CR-001 is counter-evidence.

Finance prediction skips unused statistics enrichment. Generic prediction reuses a content-keyed statistics cache (32 entries, 60 seconds, copies on return); changed inputs use a different key. Direct statistics errors are still returned; optional enrichment failure cannot hide diagnosis.

Default live demo uses deterministic rules with ML disabled and LLM_PROVIDER=stub. Optional inference and its experimental limitations are documented in [INFERENCE_MODES_EN.md](INFERENCE_MODES_EN.md). Finance rule scores/confidence may remain null. No percentage is invented for missing fields.

## Evaluation and evidence

The VIP sample contains 15 records and three supported client chains. Removing notifications returns insufficient_data. [BENCHMARK_EN.md](BENCHMARK_EN.md) reports a frozen 24-case synthetic benchmark, including initial-cause-correct, duplicate, ambiguous, noisy, late and incomplete scenarios, plus symptoms-only ablation. It is not real-world or independent held-out accuracy. See [TEST_RESULTS_EN.md](TEST_RESULTS_EN.md) and [DEMO_EN.md](DEMO_EN.md) for reproducible checks and presentation.
