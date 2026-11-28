# Diagnosis Logic (`/v1/predictions`)

> Current finance workflow and computed statistics: [FINANCE_WORKFLOW.md](FINANCE_WORKFLOW.md). References below to unfinished statistics describe the earlier integration stage.

Owner: Yehor (diagnosis). AI integration: Anton.

This document describes the implemented behaviour of
`services/python-analytics/scripts/prediction.py`. The shared result contract is
version 0.1: this engine still emits the same core fields (`status`, `rootCause`,
`hypotheses`, `explanation`) and leaves the new optional fields at their
defaults, so the Java models, JSON Schemas and frontend examples remain valid.

`POST /api/predictions` on Java forwards to `POST /v1/predictions` on Python.
In `ANALYTICS_MODE=live` this engine runs; `/v1/statistics` remains a
`501 NOT_IMPLEMENTED` stub until Anton implements it. `ANALYTICS_MODE=mock` is
the default demo mode and returns labelled fixtures instead of running the
engine. The Docker demo uses `mock`; enable `live` to evaluate real evidence.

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
4. **Scores evidence balances.** A hypothesis is `sufficient` only when all of
   the following hold:
   - at least 2 supporting evidence items;
   - at least 2 independent sources;
   - supporting evidence leads contradicting evidence by at least 2 items;
   - at least one supporting item precedes the first impact.

   These are conservative deterministic rules, not a probability.
5. **Chooses a result.** If exactly one hypothesis is sufficient, the status is
   `completed`, `rootCause` is that hypothesis title, and `H1` is the best
   candidate. If no hypothesis is sufficient, or two hypotheses have an equal
   balance, the status is `insufficient_data` and `rootCause` is `null`.
6. **Explains.** The explanation names the concrete evidence IDs, their sources
   and timestamps, the first impact anchor, the strongest alternative, the
   missing information, and the limitation that temporal correlation does not
   prove causation.

## Output guarantees

- Every ID in `supportingEvidenceIds` and `contradictingEvidenceIds` exists in
  the request; `validate_result` rejects the whole result otherwise.
- The same evidence ID cannot appear as both support and contradiction in one
  hypothesis.
- Hypothesis IDs are unique (`H1…Hn`).
- A `completed` result always has a `rootCause` equal to one of its hypothesis
  titles. An `insufficient_data` result never has a `rootCause`.
- `incidentId` is echoed from the request, not invented.
- Statistical observations and AI reviews can only add existing evidence IDs;
  they cannot create facts or bypass validation.

## Integration points

### Fixed operation dispatch

`analytics_service/service.py::ScriptService.run` dispatches only the two enum
operations. HTTP input cannot select a script path or command:

- `Operation.STATISTICS` → `scripts.statistics.run(data)`;
- `Operation.PREDICTION` → `scripts.prediction.run(data, observations=...)`.

### Statistics (Anton)

When statistics is available, `ScriptService` calls `statistics.run(data)` and
passes the resulting `observations` to `prediction.run`. An observation can link
one of its `evidenceIds` to a hypothesis when its description matches a family.
It never makes a single-source hypothesis sufficient. While statistics still
raises `NotImplementedError`, diagnosis runs without observations.

`analytics_service/service.py` imports this module behind a guard. If the module
is missing or temporarily fails to import, only `/v1/statistics` returns
`NOT_IMPLEMENTED`; diagnosis keeps working. `scripts/statistics.py` itself is
owned by its author and is not modified by the diagnosis change.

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
as a test substitute; no LLM/provider is called by the current code.

## Java integration (Maksim / Vlad)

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
non-existent evidence IDs, event order, statistical observation linking and the
optional AI hook.

## Limitations

- Signal extraction is keyword-based (English plus basic Slovak terms). It is
  intentionally transparent for the hackathon prototype, not a general NLP model.
- The scoring thresholds are engineering heuristics. The API does not expose a
  probability and the explanation explicitly avoids claiming statistical
  confidence.
- Free-text explanations are deterministic and can only reference evidence that
  was actually supplied.
