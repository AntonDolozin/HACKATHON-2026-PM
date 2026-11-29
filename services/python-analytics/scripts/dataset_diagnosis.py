"""Tabular-dataset diagnosis: measured associations, never invented causes.

Business datasets are cross-sectional tables. They usually carry an outcome
column (fraud, default, churn, price) and many candidate drivers, but no
incident timeline and no controlled comparison. This module therefore reports
the strongest *measured associations* between one outcome column and the other
columns, ranks them, and states plainly that association is not causation.

It never invents an IT-operations root cause and never reports a calibrated
probability. A result is ``completed`` only when an association clears the
documented effect-size and sample-size thresholds; otherwise it stays
``insufficient_data`` and lists the candidates as open questions.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from analytics_service.dataset_catalog import (
    MAX_TARGET_CLASSES,
    detect_target,
    _is_numeric,
    _normalize,
)
from analytics_service.models import AnalysisData
from analytics_service.models.results import (
    DiagnosisResult,
    EvidenceStep,
    Hypothesis,
    ResultMeta,
    Observation,
)
from analytics_service.models.request import Source

MIN_ROWS = 30
MIN_EFFECT = 0.20
CONFIRM_EFFECT = 0.30
MAX_HYPOTHESES = 3
MAX_SUPPORT = 8
MAX_CHAIN = 8
NULL_TOKENS = {"id", "index", "unnamed_0"}


@dataclass(frozen=True)
class _Finding:
    feature: str
    target: str
    effect: float
    kind: str
    rows: int
    direction: str
    support_ids: tuple[str, ...]

    @property
    def strength(self) -> float:
        return abs(self.effect)

    @property
    def symbol(self) -> str:
        return {"pearson": "r", "cramer": "V", "eta": "η"}[self.kind]


def _label(value: str) -> str:
    normalized = _normalize(value)
    if normalized.startswith("is_") and len(normalized) > 3:
        value = normalized[3:]
    spaced = pd.Series([value]).str.replace(r"(?<=[a-z0-9])(?=[A-Z])|_", " ", regex=True).iloc[0]
    return " ".join(spaced.lower().split()) or value


def _frames(sources: list[Source]) -> tuple[pd.DataFrame, dict[int, str]]:
    """Merge the sampled dataset source into one frame, keeping record IDs by row."""
    rows: list[dict[str, object]] = []
    record_ids: list[str] = []
    for source in sources:
        for record in source.records:
            rows.append(record.model_extra or {})
            record_ids.append(record.id)
    frame = pd.DataFrame(rows)
    return frame, dict(enumerate(record_ids))


def _excluded(column: str, target: str) -> bool:
    name = _normalize(column)
    return (column == target or name in NULL_TOKENS or name.startswith("unnamed")
            or name.endswith("_id"))


def _numeric(series: pd.Series) -> pd.Series | None:
    if pd.api.types.is_bool_dtype(series) or not _is_numeric(series):
        return None
    values = pd.to_numeric(series, errors="coerce")
    if values.notna().sum() < MIN_ROWS or values.nunique() <= 1:
        return None
    return values.astype(float)


def _categorical(series: pd.Series) -> pd.Series | None:
    if _is_numeric(series):
        return None
    text = series.astype("string").str.strip().replace("", pd.NA)
    present = int(text.notna().sum())
    if present < MIN_ROWS:
        return None
    # A column with (almost) one distinct value per row is an identifier or
    # free text, not a category. Cramér's V would report a spurious perfect
    # association for such columns.
    limit = max(2, min(MAX_TARGET_CLASSES, present // 5))
    if not 2 <= text.nunique() <= limit:
        return None
    return text


def _cramers_v(x: pd.Series, y: pd.Series) -> float | None:
    table = pd.crosstab(x, y)
    if table.shape[0] < 2 or table.shape[1] < 2:
        return None
    observed = table.to_numpy(dtype=float)
    total = observed.sum()
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / total
    with np.errstate(divide="ignore", invalid="ignore"):
        chi2 = np.nansum((observed - expected) ** 2 / expected)
    denominator = total * min(table.shape[0] - 1, table.shape[1] - 1)
    if denominator <= 0:
        return None
    return float(math.sqrt(max(0.0, chi2) / denominator))


def _correlation_ratio(feature: pd.Series, target: pd.Series) -> float | None:
    frame = pd.DataFrame({"x": feature, "y": target}).dropna()
    if len(frame) < MIN_ROWS:
        return None
    grand = frame["x"]
    total = float(((grand - grand.mean()) ** 2).sum())
    if total <= 0:
        return None
    between = 0.0
    for _, group in frame.groupby("y"):
        between += len(group) * float((group["x"].mean() - grand.mean()) ** 2)
    return float(math.sqrt(max(0.0, between / total)))


def _support_ids(frame: pd.DataFrame, ids: dict[int, str], feature: str,
                 target: str, binary: bool) -> tuple[str, ...]:
    """Pick up to eight records where the measured pattern is most visible."""
    series = frame[feature]
    numeric = _numeric(series)
    if numeric is not None and binary:
        values = frame[target]
        classes = sorted(values.dropna().astype(str).unique())
        positive = classes[-1]
        mask = values.astype(str) == positive
        mean = float(numeric.mean())
        sign = 1.0
        if mask.sum() >= 2:
            sign = 1.0 if float(numeric[mask].mean()) >= mean else -1.0
        ranked = ((numeric - mean) * sign).where(mask)
        chosen = ranked.dropna().sort_values(ascending=False).head(MAX_SUPPORT)
    elif numeric is not None:
        ranked = (numeric - float(numeric.median())).abs()
        chosen = ranked.dropna().sort_values(ascending=False).head(MAX_SUPPORT)
    else:
        values = frame[target].dropna().astype(str)
        positive = sorted(values.unique())[-1]
        mask = frame[target].astype(str) == positive
        mode = frame.loc[mask, feature].astype("string").mode()
        if not mode.empty:
            mask = mask & (frame[feature].astype("string") == mode.iloc[0])
        chosen = frame.loc[mask, feature].head(MAX_SUPPORT)
    return tuple(ids[int(index)] for index in chosen.index if int(index) in ids)


def _finding(frame: pd.DataFrame, ids: dict[int, str], feature: str,
             target: str, target_kind: str) -> _Finding | None:
    if _excluded(feature, target) or feature not in frame or target not in frame:
        return None
    series = frame[feature]
    numeric = _numeric(series)
    if numeric is None:
        categorical = _categorical(series)
        if categorical is None:
            return None
        paired = pd.DataFrame({"x": categorical, "y": frame[target]}).dropna()
        if len(paired) < MIN_ROWS:
            return None
        y = paired["y"]
        if target_kind == "numeric":
            numeric_target = pd.to_numeric(y, errors="coerce").astype(float)
            effect = _correlation_ratio(numeric_target, paired["x"])
            kind = "eta"
        else:
            effect = _cramers_v(paired["x"], y.astype(str))
            kind = "cramer"
        if effect is None:
            return None
        return _Finding(feature, target, effect, kind, len(paired), "associated",
                        _support_ids(frame, ids, feature, target, binary=False))

    paired = pd.DataFrame({"x": numeric, "y": frame[target]}).dropna()
    if len(paired) < MIN_ROWS:
        return None
    if target_kind == "numeric":
        y = pd.to_numeric(paired["y"], errors="coerce").astype(float)
        if y.nunique() <= 1:
            return None
        effect = float(np.corrcoef(paired["x"].to_numpy(), y.to_numpy())[0, 1])
        if not math.isfinite(effect):
            return None
        direction = "moves with" if effect >= 0 else "moves opposite to"
        return _Finding(feature, target, effect, "pearson", len(paired), direction,
                        _support_ids(frame, ids, feature, target, binary=False))

    classes = sorted(paired["y"].astype(str).unique())
    if not 2 <= len(classes) <= MAX_TARGET_CLASSES:
        return None
    if len(classes) > 2:
        effect = _correlation_ratio(paired["x"], paired["y"].astype(str))
        if effect is None or not math.isfinite(effect):
            return None
        return _Finding(feature, target, effect, "eta", len(paired), "differs across",
                        _support_ids(frame, ids, feature, target, binary=False))
    positive = classes[-1]
    indicator = (paired["y"].astype(str) == positive).astype(float)
    effect = float(np.corrcoef(paired["x"].to_numpy(), indicator.to_numpy())[0, 1])
    if not math.isfinite(effect):
        return None
    direction = f"higher in {target}={positive}" if effect >= 0 else f"lower in {target}={positive}"
    return _Finding(feature, target, effect, "pearson", len(paired), direction,
                    _support_ids(frame, ids, feature, target, binary=True))


def _findings(frame: pd.DataFrame, ids: dict[int, str], target: str) -> list[_Finding]:
    target_series = frame[target].dropna()
    if _is_numeric(frame[target]) and target_series.nunique() > MAX_TARGET_CLASSES:
        target_kind = "numeric"
    else:
        target_kind = "categorical"
    found = [
        item for column in frame.columns
        if (item := _finding(frame, ids, column, target, target_kind)) is not None
    ]
    found.sort(key=lambda item: (-item.strength, item.feature))
    # A near-perfect linear relation usually means the two columns measure the
    # same quantity (for example Close and Adj Close), not that one is a
    # distinct driver. Report it as a duplicate-measurement limitation by
    # leaving it out of the ranked hypotheses.
    return [item for item in found
            if MIN_EFFECT <= item.strength and not (item.kind == "pearson" and item.strength >= 0.995)
            ][:MAX_HYPOTHESES]


def _title(item: _Finding) -> str:
    return f"{_label(item.feature)} is associated with {_label(item.target)}"


def _rationale(item: _Finding) -> str:
    if item.kind == "cramer":
        return (f"{_label(item.feature)} and {_label(item.target)} are associated across "
                f"{item.rows} sampled records (Cramér's V={item.strength:.2f}). "
                "The dataset is observational; this association does not show that one causes the other.")
    if item.kind == "eta":
        return (f"{_label(item.feature)} separates the values of {_label(item.target)} across "
                f"{item.rows} sampled records (correlation ratio η={item.strength:.2f}). "
                "The dataset is observational; this association does not show that one causes the other.")
    return (f"{_label(item.feature)} {item.direction} {_label(item.target)} across "
            f"{item.rows} sampled records (Pearson r={item.effect:+.2f}). "
            "The dataset is observational; this association does not show that one causes the other.")


def _profile_hypotheses(observations: list[Observation]) -> list[Hypothesis]:
    """Fallback when no outcome column exists: report measured anomalies."""
    grouped: dict[str, list[str]] = {}
    for observation in observations:
        if observation.kind != "anomaly" or not observation.metric:
            continue
        grouped.setdefault(observation.metric, []).extend(observation.evidence_ids)
    hypotheses: list[Hypothesis] = []
    for metric, refs in sorted(grouped.items(), key=lambda item: -len(item[1]))[:MAX_HYPOTHESES]:
        unique = list(dict.fromkeys(refs))[:MAX_SUPPORT]
        hypotheses.append(Hypothesis(
            id=f"H{len(hypotheses) + 1}",
            title=f"Unusual readings in {_label(metric)}",
            verdict="open",
            score=None,
            rationale=(f"{len(refs)} sampled readings of {_label(metric)} fall outside the "
                       "interquartile range. This is a data-quality finding, not an explanation "
                       "of why the outcome happened."),
            supporting_evidence_ids=unique,
            missing_information=[
                "An outcome column to test which measured factor separates the outcome",
                "A time-ordered incident window and a non-affected control group",
            ],
        ))
    return hypotheses


def run(data: AnalysisData, sources: list[Source], observations: list[Observation] | None,
        target_hint: str | None = None) -> DiagnosisResult:
    frame, ids = _frames(sources)
    observations = list(observations or ())
    quality = [item.statement or item.description
               for item in observations if item.kind == "data_quality" and (item.statement or item.description)]
    sampled = len(frame)
    uncertainty = [
        "This is an observational association in a tabular dataset, not a causal claim.",
        "The analysis uses a deterministic sample of rows, not the full history or a control group.",
    ]

    target = None
    if not frame.empty and len(frame.columns) > 1:
        try:
            target = detect_target(frame, target_hint)
        except ValueError as error:
            uncertainty.append(str(error))

    findings = _findings(frame, ids, target) if target else []
    if findings:
        top = findings[0]
        confirmed = top.strength >= CONFIRM_EFFECT and top.rows >= MIN_ROWS
        hypotheses: list[Hypothesis] = []
        for index, item in enumerate(findings, start=1):
            # A weaker association is still an association, so alternatives
            # stay open rather than being "rejected". Only the strongest one
            # can be confirmed when it clears the threshold.
            hypotheses.append(Hypothesis(
                id=f"H{index}",
                title=_title(item),
                verdict="confirmed" if confirmed and index == 1 else "open",
                score=round(min(0.85, item.strength), 3),
                rationale=(
                    _rationale(item) if index == 1 else
                    f"{_rationale(item)} The association is weaker than H1 "
                    f"(|{item.symbol}|={item.strength:.2f} vs |{top.symbol}|={top.strength:.2f}), "
                    "so it is reported as an open alternative, not as the leading explanation."
                ),
                supporting_evidence_ids=list(item.support_ids),
                missing_information=[] if confirmed and index == 1 else [
                    "A time-ordered incident window and a non-affected control group",
                ],
            ))
        if confirmed:
            confidence = round(min(0.85, max(0.05, top.strength)), 3)
            explanation = (
                f"The sampled dataset has {sampled} records and {len(frame.columns)} columns. "
                f"The strongest measured association with {_label(target)} is "
                f"{_label(top.feature)} ({top.symbol}={top.effect:+.2f}, n={top.rows}). "
                "Other columns were weaker; this is an observational association, not proof of causation, "
                "and it is not a calibrated probability.")
            result = DiagnosisResult(
                incident_id=data.incident_id,
                status="completed",
                root_cause=hypotheses[0].title,
                hypotheses=hypotheses,
                explanation=explanation,
                root_cause_hypothesis_id="H1",
                confidence=confidence,
                evidence_chain=_chain(findings, hypotheses),
                uncertainty=[*uncertainty, *quality[:3]],
            )
        else:
            explanation = (
                f"The sampled dataset has {sampled} records and {len(frame.columns)} columns. "
                f"No column clears the effect-size threshold (|{top.symbol}|≥{CONFIRM_EFFECT:.2f}) "
                f"for {_label(target)}; the strongest candidate is {_label(top.feature)} "
                f"({top.symbol}={top.effect:+.2f}, n={top.rows}). Treat the candidates as open questions.")
            result = DiagnosisResult(
                incident_id=data.incident_id,
                status="insufficient_data",
                root_cause=None,
                hypotheses=hypotheses,
                explanation=explanation,
                evidence_chain=_chain(findings, hypotheses),
                uncertainty=[*uncertainty, *quality[:3]],
            )
        return result.model_copy(update={"meta": ResultMeta(
            mode="live", llm="none", generated_at=pd.Timestamp.now(tz="UTC").to_pydatetime())})

    hypotheses = _profile_hypotheses(observations)
    explanation = (
        (f"No outcome column was detected or supplied for the {sampled}-record sample. "
         "Tabular profiling reports measured anomalies instead of a causal explanation; "
         "choose an outcome column to compare candidate drivers.")
        if hypotheses else
        (f"The {sampled}-record sample was read, but no outcome column and no measurable "
         "numeric signal were found. Choose an outcome column or supply a table with numeric columns.")
    )
    return DiagnosisResult(
        incident_id=data.incident_id,
        status="insufficient_data",
        root_cause=None,
        hypotheses=hypotheses,
        explanation=explanation,
        evidence_chain=[],
        uncertainty=[*uncertainty, *quality[:3]],
        meta=ResultMeta(mode="live", llm="none",
                        generated_at=pd.Timestamp.now(tz="UTC").to_pydatetime()),
    )


def _chain(findings: list[_Finding], hypotheses: list[Hypothesis]) -> list[EvidenceStep]:
    steps: list[EvidenceStep] = []
    for index, (item, hypothesis) in enumerate(zip(findings, hypotheses), start=1):
        steps.append(EvidenceStep(
            step=index,
            statement=_rationale(item),
            evidence_ids=list(hypothesis.supporting_evidence_ids),
        ))
        if len(steps) >= MAX_CHAIN:
            break
    return steps
