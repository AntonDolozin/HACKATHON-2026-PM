# Dataset profiling

The dataset catalog produces **observational association profiles**. It does
not train a predictor for new rows, measure held-out prediction accuracy or
identify causes. Optional incident ML is a separate path; enabling it does not
train on the selected CSV. Groq can explain the computed result but cannot
change its structured decision.

## Using real CSV files

Open `/predictions`, choose a local dataset and the **Outcome column**, then
choose its **Outcome type** if automatic inference is unsuitable:

- **Numeric measure** for prices, amounts and continuous rates, even in small
  samples or when values are rounded.
- **Classes** for fraud/churn labels and integer category codes.

Load the dataset, inspect the imported input, then save and analyze it. Reload
the dataset after changing the selected column/type. Existing stored results
are snapshots: reload and analyze new input to use the corrected adapter.

Currency symbols, thousands separators and explicit mileage units are parsed
conservatively. Numbers remain in the original column's units. Decimal-comma
formats, mixed currencies/units and arbitrary text are not guessed. Invalid
numeric values become missing; only valid paired measurements are analyzed.
Original CSV files are never rewritten. Text cells are not silently truncated.
Reserved input columns such as `id` are preserved as `column__id` rather than
overwriting contract fields.

## Interpreting results

- A hypothesis **score is an absolute effect size**, not accuracy or a
  probability. Dataset profiles return no calibrated `confidence`.
- The candidate must have at least 30 unique analytic rows. Categorical groups
  require at least 5 usable rows per level. Identifier-like columns and sparse
  categories are excluded from candidate comparisons.
- Effects are a rank correlation `rho`, correlation ratio or bias-corrected
  Cramer's V. Continuous measurement pairs are rank-transformed before the
  coefficient is computed, so a handful of corrupt or extreme rows cannot erase
  a real association; counts, class codes and group indexes keep the ordinary
  kernel because their ranks are not measurements. A leading association needs
  effect >= 0.30 and a family-wise permutation p <= 0.05, using 499 shared
  target permutations over all tested columns. The p value is also not
  prediction accuracy.
- Redundant encodings of one grouping (`country`, `country_code`,
  `country_iso2`) are recognised as a single candidate, so the bootstrap
  stability check does not treat them as three unresolved rivals. A genuinely
  different column that performs equally well still leaves the result open.
- The leader must also win at least 60 of 100 within-sample bootstrap
  resamples. Its bootstrap stability and effect percentile interval appear in
  the rationale. Tied proxies may leave the result open.
- Sampling uses content hashes and class stratification. Reordering the same
  rows does not change which values are sampled. Stratified sampling reserves a
  floor of 5 rows per class even when that class is rare, so a legitimate
  0.5% positive rate still yields a usable sample. Full-file and sample
  coverage are reported; small samples cannot guarantee population
  representativeness.
- Exact repeated analytic rows do not add independent support. This is a
  conservative duplicate policy, not proof that all remaining rows are
  independent. Repeated entities and time dependence need a dedicated design.
- Synthetic/invalid time is a transport placeholder. Such sources do not
  generate a factual timeline or temporal-change claims.
- Near-perfect associations are retained with a duplicate/leakage warning.
  For example, stock Close and Adj Close are related measures, and Bank
  Marketing `duration` is unavailable before the call. Define the forecast
  horizon and allowed features before treating any relation as predictive.
- Cited record IDs are examples. The coefficient uses all reported valid pairs,
  not only those displayed IDs.

`insufficient_data` explains whether the outcome is absent, constant, too
sparse, or has no supported/stable leading association. It does not mean the
CSV failed to load. HTTP envelopes are bounded by serialized UTF-8 byte size.

## Regression checks

From `services/python-analytics`:

```powershell
uv run --locked python -m unittest discover -s tests -v
uv run --locked --all-extras python -m unittest discover -s tests_optional -v
```

`test_dataset_regressions.py` covers small continuous outcomes, malformed
numbers, equivalent encodings, duplicates, reserved fields, dates, Unicode
limits, rare-class sampling and random negative controls. Optional ML CV groups
hypotheses by incident, and its metrics are labeled as synthetic training data.
An independent real-data holdout with appropriate baselines is still required
before making claims about predictive performance.
