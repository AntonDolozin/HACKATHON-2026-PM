# Synthetic diagnosis benchmark

synthetic scenario benchmark; not independent held-out or public-data accuracy

live deterministic rules; optional ML and LLM disabled

| Input | N | Exact root cause (includes abstention) | Top-1 on positive cases | Initial false-positive rate | Insufficient precision | Insufficient recall | Macro F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all-sources | 24 | 100.0% | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| symptoms-only | 24 | 33.3% | 0.0% | 0.0% | 33.3% | 100.0% | 10.0% |

Top-1 uses the selected hypothesis, not array order. It is measured only on cases with a known non-null cause. The initial false-positive denominator contains cases with an initial hypothesis that is not the expected winner. Macro F1 includes abstention as a class.

## Per-case results (all sources)

| Case | Scenario | Expected | Predicted | Exact |
| --- | --- | --- | --- | --- |
| case-001 | base hidden cause | gateway | gateway | yes |
| case-002 | unrelated noise | gateway | gateway | yes |
| case-003 | missing optional column | gateway | gateway | yes |
| case-004 | shuffled rows | gateway | gateway | yes |
| case-005 | duplicate event | gateway | gateway | yes |
| case-006 | unsupported initial theory | gateway | gateway | yes |
| case-007 | renamed entities | gateway | gateway | yes |
| case-008 | rephrased symptom | gateway | gateway | yes |
| case-009 | initial cause correct | rates | rates | yes |
| case-010 | initial cause with noise | rates | rates | yes |
| case-011 | initial cause shuffled | rates | rates | yes |
| case-012 | initial cause duplicate event | rates | rates | yes |
| case-013 | different rate magnitude | rates | rates | yes |
| case-014 | source display name | rates | rates | yes |
| case-015 | symptoms only | insufficient_data | insufficient_data | yes |
| case-016 | one unexplained closure | insufficient_data | insufficient_data | yes |
| case-017 | missing notifications | insufficient_data | insufficient_data | yes |
| case-018 | undelivered notifications | insufficient_data | insufficient_data | yes |
| case-019 | late misleading notifications | insufficient_data | insufficient_data | yes |
| case-020 | one client only | insufficient_data | insufficient_data | yes |
| case-021 | single source only | insufficient_data | insufficient_data | yes |
| case-022 | two competing complete causes | insufficient_data | insufficient_data | yes |
| case-023 | non-finance structured sources | resource | resource | yes |
| case-024 | non-finance structured sources | configuration | configuration | yes |

## Limitations

The cases are manually specified synthetic transformations of the repository VIP sample and explicit generic scenarios, authored after rule development. They are not independent held-out observations and do not establish real-world accuracy, causation, calibrated confidence, or performance on public finance data. Related variations are correlated. Inputs and gold answers are stored separately; the analyzer receives inputs only.

Case-set SHA-256: `7281ddee1b13a7ff012239f13e5badba479238253ea8c03d5bf32865ceb9cc56`.

Reproduce from repository root: `uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --output docs/benchmark-results.json --markdown docs/BENCHMARK_EN.md`.
