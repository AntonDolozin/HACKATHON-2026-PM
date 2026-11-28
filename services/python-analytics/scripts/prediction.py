"""Evidence-based differential diagnosis for IT operations incidents.

The module compares a small set of candidate hypotheses using only the supplied
symptoms and evidence. It is deliberately deterministic and inspectable:

* every hypothesis lists supporting and contradicting evidence IDs;
* every reference is checked against the input before the result is returned;
* event timestamps are used to prefer causes that precede the first impact;
* a result is ``insufficient_data`` when support is missing, single-sourced,
  contradicted, or does not precede the observed impact.

The assessment is a heuristic, not a statistically calibrated probability.
Temporal order and repeated observations do not prove causation.

Integration points
------------------
``run(data, observations=None, ai_review=None)``

* ``observations`` are the structured observations produced by
  ``scripts.statistics.run`` (Anton's component). When available they may link
  additional existing evidence IDs to a hypothesis, but they never make a
  single-source hypothesis sufficient.
* ``ai_review`` is an optional callback owned by Anton's AI integration. It
  receives ``(AnalysisData, tuple_of_hypothesis_keys)`` and may return a
  mapping ``{hypothesis_key: {"supportingEvidenceIds": [...],
  "contradictingEvidenceIds": [...], "missingInformation": [...]}}``.
  Unknown or malformed IDs are ignored and logged; AI output can never bypass
  the final reference validation. The callback is disabled by default.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Mapping, Sequence

from analytics_service.models import AnalysisData, DiagnosisResult, Evidence
from analytics_service.models.results import Hypothesis, Observation

logger = logging.getLogger(__name__)

MIN_SUPPORTING_EVIDENCE = 2
MIN_INDEPENDENT_SOURCES = 2
MIN_EVIDENCE_LEAD = 2


def _terms(*values: str) -> re.Pattern[str]:
    """Compile a whole-term regex; longer terms win over their prefixes."""
    alternatives = "|".join(re.escape(value) for value in sorted(values, key=len, reverse=True))
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


@dataclass(frozen=True)
class _Family:
    key: str
    title: str
    pattern: re.Pattern[str]
    missing: tuple[str, ...]


# Candidate explanations are generic IT Ops failure modes. Terms include basic
# Slovak spellings because the user interface is Slovak; scenarios may be English.
_FAMILIES: tuple[_Family, ...] = (
    _Family(
        "traffic",
        "Increased traffic or request volume",
        _terms(
            "traffic", "request rate", "request volume", "requests per second", "rps", "qps",
            "throughput", "concurrent users", "active users", "visitors", "page views",
            "load spike", "load increase", "high load", "system load", "workload", "demand",
            "prevádzka", "požiadavky", "zaťaženie", "návštevnosť",
        ),
        (
            "Request-rate or traffic metrics for the period before and during the incident",
            "Service capacity limits and the point at which it saturates",
        ),
    ),
    _Family(
        "configuration",
        "Configuration or deployment change",
        _terms(
            "configuration", "config", "deployment", "deployed", "deploy", "release", "released",
            "rollout", "feature flag", "retry", "retries", "retried", "retrying", "retry limit",
            "retry policy", "retry setting", "backoff", "timeout setting", "settings", "setting",
            "change history", "rollback", "rolled back", "reverted", "revert", "version change",
            "migration", "konfigurácia", "nastavenie", "zmena", "nasadenie", "vydanie",
            "opakovanie", "pokus",
        ),
        (
            "Configuration and deployment history for the affected component",
            "A diff of the changed setting and the time it was applied",
            "Whether the change was rolled back or reproduced in a safe environment",
        ),
    ),
    _Family(
        "dependency",
        "Downstream dependency degradation",
        _terms(
            "downstream", "dependency", "dependent service", "external service", "third party",
            "third-party", "database", "db", "cache", "queue", "broker", "connection pool",
            "slow query", "databáza", "závislý", "fronta", "vyrovnávacia pamäť",
        ),
        (
            "Latency, error and saturation metrics for the downstream dependency",
            "The dependency's health status and timeout budget during the incident",
        ),
    ),
    _Family(
        "resource",
        "Resource saturation on the affected component",
        _terms(
            "cpu", "memory", "ram", "heap", "disk", "garbage collection", "gc", "thread pool",
            "threads", "file descriptors", "saturation", "oom", "out of memory", "swap", "i/o",
            "procesor", "pamäť",
        ),
        (
            "CPU, memory, disk and connection-pool metrics for the affected component",
            "A saturation baseline from before the incident",
        ),
    ),
    _Family(
        "network",
        "Network or DNS failure",
        _terms(
            "network", "dns", "packet loss", "firewall", "routing", "route", "connection reset",
            "tcp", "tls", "bandwidth", "packets", "sieť", "smerovanie",
        ),
        (
            "Network latency, DNS resolution and packet-loss measurements",
            "Connectivity checks between the affected components",
        ),
    ),
    _Family(
        "data",
        "Data volume or batch-processing change",
        _terms(
            "data volume", "data growth", "batch", "backfill", "index", "dataset", "cache miss",
            "cache misses", "queue backlog", "payload size", "large payload", "dáta", "dávka",
        ),
        (
            "Data-volume and batch-job metrics for the incident window",
            "The schedule and size of the affected data operation",
        ),
    ),
)

_FAMILY_BY_KEY = {family.key: family for family in _FAMILIES}
_FAMILY_ORDER = {family.key: index for index, family in enumerate(_FAMILIES)}
_DIRECTIONAL = frozenset({"traffic", "dependency", "resource", "network", "data"})

_IMPACT = _terms(
    "latency", "response time", "slow", "slower", "slowdown", "error rate", "error", "errors",
    "5xx", "timeout", "timeouts", "timed out", "unavailable", "outage", "degraded",
    "degradation", "failure", "failures", "failed", "alert", "p95", "p99", "duration", "crash",
    "crashed", "high cpu", "cpu usage", "memory usage", "saturated", "saturation",
    "dropped requests", "affected users", "latencia", "odozva", "chyby", "výpadok",
    "spomalenie", "zlyhanie",
)
_CLAUSE_SPLIT = re.compile(r"[.;!?]|\b(?:but|however|whereas|while|although|then)\b", re.IGNORECASE)
_NEGATION = re.compile(
    r"\b(?:no|not|never|without|none|zero|unchanged|stable|flat|normal|"
    r"did\s+not|didn't|does\s+not|doesn't|was\s+not|wasn't|is\s+not|isn't|"
    r"remains?|remained|stayed)\b",
    re.IGNORECASE,
)
_INCREASE = re.compile(
    r"\b(?:increase[ds]?|rising|rise|rose|risen|spike[ds]?|surge[ds]?|grow|grew|"
    r"doubled|tripled|higher|jump(?:ed)?|raised|elevated|more|high|above)\b",
    re.IGNORECASE,
)
_DECREASE = re.compile(
    r"\b(?:decrease[ds]?|drop(?:ped)?|declin(?:e|ed)|reduc(?:e|ed)|lower(?:ed)?|"
    r"fell|fall|down|less|flat|unchanged|stable|normal)\b",
    re.IGNORECASE,
)
_ROLLBACK = re.compile(r"\b(?:rollback|rolled\s+back|revert(?:ed)?)\b", re.IGNORECASE)
_RETRY = re.compile(r"\b(?:retry|retries|retried|retrying|backoff)\b", re.IGNORECASE)
_DEPLOY = re.compile(r"\b(?:deploy(?:ed|ment)?|release[ds]?|rollout)\b", re.IGNORECASE)

ReviewPayload = Mapping[str, Mapping[str, Sequence[str]]]
AiReview = Callable[[AnalysisData, tuple[str, ...]], ReviewPayload | None]


@dataclass(frozen=True)
class _Assessment:
    supporting: frozenset[str]
    contradicting: frozenset[str]
    impact: bool


@dataclass
class _Draft:
    key: str
    title: str
    supporting: list[str] = field(default_factory=list)
    contradicting: list[str] = field(default_factory=list)
    observations: list[str] = field(default_factory=list)
    extra_missing: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    sources: int = 0
    precedence: bool = False
    sufficient: bool = False

    @property
    def balance(self) -> int:
        return len(self.supporting) - len(self.contradicting)


def _classify_text(text: str) -> _Assessment:
    """Classify each clause by family and by the direction of the observation."""
    supporting: set[str] = set()
    contradicting: set[str] = set()
    impact = False
    for clause in _CLAUSE_SPLIT.split(text):
        if not clause or not clause.strip():
            continue
        negated = bool(_NEGATION.search(clause))
        for family in _FAMILIES:
            if not family.pattern.search(clause):
                continue
            if negated:
                contradicting.add(family.key)
            elif family.key == "configuration" and _ROLLBACK.search(clause):
                contradicting.add(family.key)
            elif family.key in _DIRECTIONAL and _DECREASE.search(clause) and not _INCREASE.search(clause):
                contradicting.add(family.key)
            else:
                supporting.add(family.key)
        if _IMPACT.search(clause) and not negated:
            impact = True
    return _Assessment(frozenset(supporting), frozenset(contradicting), impact)


def _obvious_family(symptoms: Sequence[str]) -> str | None:
    """Derive the first explanation a responder would try, without hardcoding an answer."""
    text = " ".join(symptoms)
    if not text.strip():
        return None
    for family in _FAMILIES:
        if family.pattern.search(text):
            return family.key
    # A generic latency symptom most often starts as a traffic hypothesis.
    return "traffic"


def _title_for(key: str, observation_text: str) -> str:
    family = _FAMILY_BY_KEY[key]
    if key == "configuration":
        if _RETRY.search(observation_text):
            return "Retry configuration change"
        if _DEPLOY.search(observation_text):
            return "Deployment or release change"
    return family.title


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _dedupe(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _candidate_keys(data: AnalysisData, assessments: Mapping[str, _Assessment],
                    observation_keys: set[str]) -> list[str]:
    if not data.symptoms and not data.evidence and not observation_keys:
        return []
    keys: list[str] = []

    def add(key: str | None) -> None:
        if key is not None and key not in keys:
            keys.append(key)

    add(_obvious_family(data.symptoms))
    for family in _FAMILIES:
        if family.key in observation_keys or any(
                family.key in item.supporting or family.key in item.contradicting
                for item in assessments.values()):
            add(family.key)
    # Always keep at least one alternative so the caller can compare hypotheses.
    for fallback in ("traffic", "configuration"):
        if len(keys) < 2:
            add(fallback)
    return keys


def _observation_effects(observations: Sequence[Observation],
                         known_ids: set[str]) -> tuple[dict[str, list[str]], dict[str, list[str]],
                                                       dict[str, list[str]]]:
    support: dict[str, list[str]] = {}
    contradict: dict[str, list[str]] = {}
    used: dict[str, list[str]] = {}
    for observation in observations:
        ids = [evidence_id for evidence_id in observation.evidence_ids if evidence_id in known_ids]
        if not ids:
            continue
        assessment = _classify_text(observation.description or observation.statement or "")
        for key in assessment.supporting:
            support.setdefault(key, []).extend(ids)
            used.setdefault(key, []).append(observation.id)
        for key in assessment.contradicting:
            contradict.setdefault(key, []).extend(ids)
            used.setdefault(key, []).append(observation.id)
    return support, contradict, used


def _build_drafts(data: AnalysisData, observations: Sequence[Observation]) -> tuple[
        list[_Draft], datetime | None, str | None, dict[str, _Assessment], dict[str, Evidence], dict[str, list[str]]]:
    by_id = {evidence.id: evidence for evidence in data.evidence}
    assessments = {evidence.id: _classify_text(evidence.observation) for evidence in data.evidence}
    impact_ids = sorted(
        (evidence.id for evidence in data.evidence if assessments[evidence.id].impact),
        key=lambda evidence_id: (by_id[evidence_id].timestamp, evidence_id),
    )
    onset = by_id[impact_ids[0]].timestamp if impact_ids else None
    onset_id = impact_ids[0] if impact_ids else None

    observation_support, observation_contradict, observations_used = _observation_effects(
        observations, set(by_id)
    )

    keys = _candidate_keys(data, assessments,
                           set(observation_support) | set(observation_contradict))
    if not keys:
        return [], onset, onset_id, assessments, {}, observations_used

    drafts: list[_Draft] = []
    for key in keys:
        relevant_text = " ".join(
            evidence.observation for evidence in data.evidence
            if key in assessments[evidence.id].supporting or key in assessments[evidence.id].contradicting
        )
        draft = _Draft(key=key, title=_title_for(key, relevant_text))

        supporting: set[str] = set()
        contradicting: set[str] = set()
        for evidence in data.evidence:
            assessment = assessments[evidence.id]
            if key in assessment.contradicting:
                contradicting.add(evidence.id)
            elif key in assessment.supporting:
                supporting.add(evidence.id)
        supporting.update(observation_support.get(key, ()))
        contradicting.update(observation_contradict.get(key, ()))
        # A single evidence item cannot be both support and contradiction.
        supporting.difference_update(contradicting)

        order = lambda evidence_id: (by_id[evidence_id].timestamp, evidence_id)
        draft.supporting = sorted(supporting, key=order)
        draft.contradicting = sorted(contradicting, key=order)
        draft.observations = _dedupe(observations_used.get(key, []))
        drafts.append(draft)

    return drafts, onset, onset_id, assessments, by_id, observations_used


def _base_missing(key: str, supporting_evidence: Sequence[Evidence]) -> list[str]:
    """Drop generic requests that the supporting evidence already answers."""
    family = _FAMILY_BY_KEY[key]
    text = " ".join(evidence.observation.lower() for evidence in supporting_evidence)
    context = text + " " + " ".join(evidence.source.lower() for evidence in supporting_evidence)
    missing = list(family.missing)
    if key == "configuration":
        if any(token in context for token in ("change", "deploy", "config", "release", "retry",
                                              "setting", "version")):
            missing = [item for item in missing
                       if not item.startswith("Configuration and deployment history")]
        if re.search(r"\bfrom\s+\d+\s+to\s+\d+\b|\bdiff\b", text):
            missing = [item for item in missing if not item.startswith("A diff of")]
    elif key == "traffic" and any(token in context for token in (
            "request rate", "traffic", "rps", "throughput", "load-balancer", "requests per second")):
        missing = [item for item in missing if not item.startswith("Request-rate")]
    elif key == "resource" and any(token in context for token in ("cpu", "memory", "disk", "metric")):
        missing = [item for item in missing if not item.startswith("CPU, memory")]
    elif key == "dependency" and any(token in context for token in (
            "latency", "error", "timeout", "metric", "downstream", "database")):
        missing = [item for item in missing if not item.startswith("Latency, error")]
    return missing


def _finalize(draft: _Draft, onset: datetime | None, by_id: Mapping[str, Evidence]) -> None:
    family = _FAMILY_BY_KEY[draft.key]
    chronological = lambda evidence_id: (by_id[evidence_id].timestamp, evidence_id)
    draft.supporting.sort(key=chronological)
    draft.contradicting.sort(key=chronological)
    supporting_evidence = [by_id[evidence_id] for evidence_id in draft.supporting]
    draft.sources = len({evidence.source for evidence in supporting_evidence})
    draft.precedence = (onset is not None
                        and any(evidence.timestamp <= onset for evidence in supporting_evidence))
    draft.sufficient = (
        len(draft.supporting) >= MIN_SUPPORTING_EVIDENCE
        and draft.sources >= MIN_INDEPENDENT_SOURCES
        and len(draft.supporting) >= len(draft.contradicting) + MIN_EVIDENCE_LEAD
        and draft.precedence
    )

    missing: list[str] = _base_missing(draft.key, supporting_evidence)
    if not draft.supporting:
        missing.insert(0, f"Evidence linking {family.title.lower()} to the reported symptom")
    if draft.contradicting:
        missing.append("An explanation for the evidence that contradicts this hypothesis")
    if draft.supporting and onset is None:
        missing.append("A timestamped impact observation to establish event order")
    if draft.supporting and onset is not None and not draft.precedence:
        missing.append("Evidence that the suspected cause precedes the observed impact")
    if draft.supporting and draft.sources < MIN_INDEPENDENT_SOURCES:
        missing.append("Independent corroboration from a second data source")
    if draft.supporting and len(draft.supporting) < MIN_SUPPORTING_EVIDENCE:
        missing.append("A second supporting observation")
    if draft.sufficient:
        missing.append("A controlled rollback or reproduction that confirms the causal link")
    draft.missing = _dedupe([*missing, *draft.extra_missing])[:6]


def _apply_review(drafts: list[_Draft], data: AnalysisData, ai_review: AiReview | None) -> bool:
    """Merge optional external review; never accept invented evidence IDs."""
    if ai_review is None:
        return False
    known_ids = {evidence.id for evidence in data.evidence}
    by_key = {draft.key: draft for draft in drafts}
    try:
        payload = ai_review(data, tuple(draft.key for draft in drafts))
    except Exception:  # AI provider outage or malformed callback: keep deterministic result.
        logger.warning("Optional AI review failed; using the deterministic diagnosis", exc_info=True)
        return False
    if payload is None:
        return False
    if not isinstance(payload, Mapping):
        logger.warning("Ignoring AI review: expected a mapping, got %s", type(payload).__name__)
        return False

    changed = False
    for key, review in payload.items():
        draft = by_key.get(key)
        if draft is None:
            logger.warning("Ignoring AI review for unknown hypothesis %r", key)
            continue
        if not isinstance(review, Mapping):
            logger.warning("Ignoring malformed AI review for hypothesis %r", key)
            continue
        for field_name, target in (("supportingEvidenceIds", draft.supporting),
                                   ("contradictingEvidenceIds", draft.contradicting)):
            values = review.get(field_name, ())
            if isinstance(values, str) or not isinstance(values, Sequence):
                logger.warning("Ignoring malformed %s in AI review for %r", field_name, key)
                continue
            for evidence_id in values:
                if not isinstance(evidence_id, str) or evidence_id not in known_ids:
                    logger.warning("Ignoring AI review evidence ID %r: not present in the request", evidence_id)
                    continue
                if evidence_id not in target:
                    target.append(evidence_id)
                    changed = True
        draft.supporting = [item for item in draft.supporting if item not in set(draft.contradicting)]
        missing = review.get("missingInformation", ())
        if isinstance(missing, str) or not isinstance(missing, Sequence):
            logger.warning("Ignoring malformed missingInformation in AI review for %r", key)
        else:
            for item in missing:
                if isinstance(item, str) and item.strip():
                    draft.extra_missing.append(item)
                    changed = True
    return changed


def _evidence_labels(ids: Sequence[str], by_id: Mapping[str, Evidence]) -> str:
    return ", ".join(f"{evidence_id} ({by_id[evidence_id].source} at "
                     f"{_timestamp(by_id[evidence_id].timestamp)})" for evidence_id in ids)


def _order_key(draft: _Draft) -> tuple[bool, int, int, int, bool, int]:
    return (
        not draft.sufficient,
        -draft.balance,
        -len(draft.supporting),
        -draft.sources,
        not draft.precedence,
        _FAMILY_ORDER[draft.key],
    )


def _tie_key(draft: _Draft) -> tuple[int, int, int, bool]:
    return draft.balance, len(draft.supporting), draft.sources, draft.precedence


def _alternative_note(ordered: Sequence[_Draft], by_id: Mapping[str, Evidence]) -> str | None:
    for draft in ordered[1:]:
        if draft.contradicting:
            return (f'Alternative "{draft.title}" is contradicted by '
                    f"{_evidence_labels(draft.contradicting, by_id)}.")
        if draft.supporting:
            return (f'Alternative "{draft.title}" is supported only by '
                    f"{_evidence_labels(draft.supporting, by_id)}.")
    return None


def _explain_completed(top: _Draft, ordered: Sequence[_Draft], onset_id: str | None,
                       by_id: Mapping[str, Evidence], ai_used: bool) -> str:
    parts = [f'The best-supported hypothesis is "{top.title}" (H1).']
    if top.supporting:
        parts.append(f"It is supported by {_evidence_labels(top.supporting, by_id)}.")
    if onset_id is not None:
        anchor = by_id[onset_id]
        parts.append(
            f"The first recorded impact is {onset_id} ({anchor.source} at "
            f"{_timestamp(anchor.timestamp)}); the supporting cause evidence is recorded at or before it."
        )
    else:
        parts.append("No timestamped impact evidence was supplied, so the event order is not confirmed.")
    if top.contradicting:
        parts.append(f"It is contradicted by {_evidence_labels(top.contradicting, by_id)}.")
    alternative = _alternative_note(ordered, by_id)
    if alternative:
        parts.append(alternative)
    if top.observations:
        parts.append(f"Statistical observation(s) {', '.join(top.observations)} linked evidence to this hypothesis.")
    if ai_used:
        parts.append("An optional external review contributed validated evidence links.")
    parts.append(
        "This is a deterministic heuristic comparison of the supplied evidence, not a "
        "statistically calibrated probability; temporal precedence and correlation do not prove causation."
    )
    if top.missing:
        parts.append(f"Confirmation still requires: {'; '.join(top.missing[:2])}.")
    return " ".join(parts)


def _explain_insufficient(ordered: Sequence[_Draft], onset_id: str | None, ambiguous: bool,
                          by_id: Mapping[str, Evidence]) -> str:
    parts = ["There is not enough consistent evidence to select a root cause."]
    if not ordered:
        parts.append("No symptoms or evidence were supplied.")
        parts.append(
            "This is a deterministic heuristic assessment; no probability is estimated from missing data."
        )
        return " ".join(parts)

    top = ordered[0]
    parts.append(
        f'Leading candidate H1 ("{top.title}") has supporting evidence '
        f"{_evidence_labels(top.supporting, by_id) if top.supporting else 'none'} and "
        f"contradicting evidence {_evidence_labels(top.contradicting, by_id) if top.contradicting else 'none'}."
    )
    reasons: list[str] = []
    if ambiguous:
        reasons.append(
            f"Two hypotheses have an equally strong evidence balance (H1 and H2), so the evidence does not distinguish them."
        )
    if not top.supporting:
        reasons.append("No evidence item directly supports the leading candidate.")
    else:
        if len(top.supporting) < MIN_SUPPORTING_EVIDENCE:
            reasons.append(
                f"Only {len(top.supporting)} evidence item supports the leading candidate; "
                f"at least {MIN_SUPPORTING_EVIDENCE} are required."
            )
        if top.sources < MIN_INDEPENDENT_SOURCES:
            reasons.append(
                "All supporting evidence comes from a single source; independent corroboration is missing."
            )
        if len(top.supporting) < len(top.contradicting) + MIN_EVIDENCE_LEAD:
            reasons.append("Contradicting evidence offsets the available support.")
        if onset_id is None:
            reasons.append("No timestamped impact evidence establishes the event order.")
        elif not top.precedence:
            reasons.append(
                "The supporting evidence does not precede the first recorded impact, so only correlation is established."
            )
    if not reasons:
        reasons.append("No hypothesis meets the minimum support, independence and temporal-order rules.")
    parts.append(" ".join(reasons))
    alternative = _alternative_note(ordered, by_id)
    if alternative:
        parts.append(alternative)
    parts.append(
        "This is a deterministic heuristic assessment, not a statistically calibrated probability; "
        "correlation alone does not establish causation. Add independent evidence or resolve the contradiction."
    )
    return " ".join(parts)


def validate_result(result: DiagnosisResult, data: AnalysisData) -> DiagnosisResult:
    """Guarantee that every structured evidence reference exists in the input."""
    known_ids = {evidence.id for evidence in data.evidence}
    titles = {hypothesis.title for hypothesis in result.hypotheses}
    hypothesis_ids: set[str] = set()
    for hypothesis in result.hypotheses:
        if hypothesis.id in hypothesis_ids:
            raise ValueError(f"Duplicate hypothesis ID: {hypothesis.id}")
        hypothesis_ids.add(hypothesis.id)
        referenced = set(hypothesis.supporting_evidence_ids) | set(hypothesis.contradicting_evidence_ids)
        unknown = referenced - known_ids
        if unknown:
            raise ValueError(
                f"Hypothesis {hypothesis.id} references evidence that is not in the request: "
                f"{', '.join(sorted(unknown))}"
            )
        overlap = set(hypothesis.supporting_evidence_ids) & set(hypothesis.contradicting_evidence_ids)
        if overlap:
            raise ValueError(
                f"Hypothesis {hypothesis.id} lists the same evidence as both support and contradiction: "
                f"{', '.join(sorted(overlap))}"
            )
    if result.incident_id != data.incident_id:
        raise ValueError("The result incidentId does not match the request")
    if result.status == "completed":
        if not result.root_cause:
            raise ValueError("A completed diagnosis requires a rootCause")
        if result.root_cause not in titles:
            raise ValueError("rootCause must name one of the reported hypotheses")
    elif result.root_cause is not None:
        raise ValueError("An insufficient_data diagnosis must not report a rootCause")
    return result


def run(data: AnalysisData, observations: Sequence[Observation] | None = None,
        ai_review: AiReview | None = None) -> DiagnosisResult:
    """Compare candidate hypotheses for the supplied incident data."""
    if data.sources:
        from .finance import run as diagnose_finance
        return diagnose_finance(data)
    drafts, onset, onset_id, _, by_id, _ = _build_drafts(data, observations or ())
    ai_used = _apply_review(drafts, data, ai_review)
    for draft in drafts:
        _finalize(draft, onset, by_id)

    ordered = sorted(drafts, key=_order_key)
    sufficient = [draft for draft in ordered if draft.sufficient]
    ambiguous = len(sufficient) > 1 and _tie_key(sufficient[0]) == _tie_key(sufficient[1])
    completed = bool(sufficient) and not ambiguous
    top = ordered[0] if ordered else None

    hypotheses = [
        Hypothesis(
            id=f"H{index}",
            title=draft.title,
            supporting_evidence_ids=draft.supporting,
            contradicting_evidence_ids=draft.contradicting,
            missing_information=draft.missing,
        )
        for index, draft in enumerate(ordered, start=1)
    ]

    if completed and top is not None:
        explanation = _explain_completed(top, ordered, onset_id, by_id, ai_used)
        result = DiagnosisResult(
            incident_id=data.incident_id,
            status="completed",
            root_cause=top.title,
            hypotheses=hypotheses,
            explanation=explanation,
        )
    else:
        explanation = _explain_insufficient(ordered, onset_id, ambiguous, by_id)
        result = DiagnosisResult(
            incident_id=data.incident_id,
            status="insufficient_data",
            root_cause=None,
            hypotheses=hypotheses,
            explanation=explanation,
        )
    return validate_result(result, data)
