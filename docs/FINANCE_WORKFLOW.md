# Computed finance workflow

Docker Compose defaults to `ANALYTICS_MODE=live`. Open `http://localhost:18080/predictions` (or `/statistics`) and:

1. Click **Load VIP churn sample**, or import JSON/CSV.
2. Review the title, symptoms and initial explanation.
3. Click **Save & analyze**. The incident is stored in Redis; Java loads its stored input, calls Python, validates references and stores results for that revision.
4. Review source counts, observations, timeline, competing hypotheses and uncertainty.
5. Reload a saved incident to retrieve results. Editing input in this screen creates a new incident, preserving the original. The API also supports appending evidence/sources to an existing incident, which increments its revision and invalidates old results.

The homepage retains its local illustrative dashboard; **Analyze incident** opens the connected workflow. The analysis screen accepts shared-contract JSON or the existing evidence CSV format (`id,source,timestamp,observation`, optional `component`). Arbitrary finance CSVs still need column mapping. Files are limited to 900 KB in the screen; server byte/row limits also apply, including source records.

## What is calculated

`scripts/statistics.py::run` delegates to `scripts/observations.py`. It counts actual supplied records, summarizes each source, sorts the complete evidence timeline and reports small samples. Missing-value rates use only explicitly supplied cells; absent optional columns are not counted as missing. No fixture baseline, anomaly score or confidence percentage is invented. The dataset-preparation helpers in `statistics.py` remain separate from this incident API; API inputs are never silently imputed or winsorised.

Source records are handled by `scripts/finance.py`; evidence-only IT incidents continue to use the existing diagnosis engine.

The finance rules compare:

- **Gateway disruption / notification sequence:** a client's declined card payment occurs within a valid gateway-maintenance window; a delivered declined-payment notification occurs after the decline and before the same client's account closure; the closure is within 24 hours of the decline.
- **Competitor rates:** a rate increase occurs before a client's CRM ticket citing `better_rate_elsewhere`, followed by the same client's closure.

A candidate needs matching chains for at least two distinct clients across at least two source IDs. Exactly one sufficiently supported candidate produces `completed`; no supported candidate or competing supported candidates produce `insufficient_data`. Repeated events for one client cannot satisfy the two-client rule. Late or undelivered notifications, missing client IDs and rate changes after closure cannot form support chains.

`initialHypothesis.title` is retained. Known rate/disruption wording is matched to its candidate; an unsupported explanation remains an open hypothesis with missing information. Finance conclusions cite only supplied record IDs. The synthetic VIP input produces 15 timeline records, three disruption chains and one unexplained closure. Removing notification evidence changes the computed diagnosis to `insufficient_data`.

These are engineering rules, not a causal estimator, trained model or calibrated probability. Without a baseline, representative control group and actual closure reasons, the output is only the best-supported candidate within the supplied sample. Hypothesis confidence and scores remain unset.

## Demo and LLM

`ANALYTICS_MODE=mock` remains available for the existing canned presentation states and contract tests. Both the health indicator and statistics result label demo mode. Changing an existing `.env` or shell environment may override Compose's default, so select `ANALYTICS_MODE=live` and recreate containers to calculate from input records.

No real LLM is called. Computed finance results use `meta.mode=live` and `meta.llm=none`. The optional stub/provider boundary is preserved for later integration.

## Verification

```powershell
docker compose up -d --build
powershell -NoProfile -ExecutionPolicy Bypass -File ./scripts/smoke.ps1
```

The smoke check supports both modes. In live mode it checks the computed result, then removes notifications and checks the changed outcome. Java and Python test suites cover compatibility, actual counts, time order, both finance explanations, missing evidence, unknown initial hypotheses, reference validation and Python source compilation.
