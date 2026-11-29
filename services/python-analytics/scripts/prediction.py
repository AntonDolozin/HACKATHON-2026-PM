"""Evidence-based differential diagnosis for IT operations incidents.

The module compares a small set of candidate hypotheses using only the supplied
symptoms and evidence. It is deliberately deterministic and inspectable:

* every hypothesis lists supporting and contradicting evidence IDs;
* every reference is checked against the input before the result is returned;
* event timestamps are used to prefer causes that precede the first impact;
* a result is ``insufficient_data`` when support is missing, single-sourced,
  contradicted, or does not precede the observed impact.

Verdicts remain deterministic rules. When the optional ML extra is installed,
the winning confidence comes from a classifier trained on simulated labels; it
is not calibrated against confirmed real incidents. Neither model confidence
nor temporal order proves causation.

Integration points
------------------
``run(data, observations=None, ai_review=None, llm_client=None)``

* ``observations`` are the structured observations produced by
  ``scripts.statistics.run`` (Anton's component). Each one is reduced to a
  measurable fact and used at the stage it can honestly support:

  - ``temporal_order``, ``anomaly``, ``lag`` and ``group_difference`` all
    compare a measured ``value`` against a ``baseline``. The direction comes
    from those numbers, not from the prose: a rise in a usage metric supports
    the failure mode that owns it, a fall contradicts it. ``anomaly`` counts as
    a rise because a reading outside its range is anomalous in either direction.
  - correlation (``metric`` containing ``~``) is *co-movement only*. It is
    cited in the rationale, the evidence chain and ``uncertainty``, it lowers
    the confidence, and it never counts towards the support threshold.
  - descriptive summaries and ``data_quality`` notes are reference material;
    they never count as support either.

  Statistics cites the records it actually read, so an observation may point at
  evidence IDs or at source-record IDs. A hypothesis can only cite evidence, so
  a record-backed measurement still moves the score, the rationale and the
  chain, but it cannot make a single-source hypothesis sufficient.

Every observation is a citation, never a probability. The rule score and verdict
are deterministic; optional ML may replace only confidence, never the verdict,
status or evidence citations.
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
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

from analytics_service.tabular import dataset_metadata
from analytics_service.llm import LlmClient, get_llm_client
from analytics_service.models import AnalysisData, DiagnosisResult, Evidence
from analytics_service.models.results import EvidenceStep, Hypothesis, Observation, ResultMeta

logger = logging.getLogger(__name__)

MIN_SUPPORTING_EVIDENCE = 2
MIN_INDEPENDENT_SOURCES = 2
MIN_EVIDENCE_LEAD = 2

# A hypothesis score is a weighted count of what the evidence shows, never a
# fitted probability. The weights sum to slightly more than one because the
# statistical bonus is capped together with the total.
SCORE_SUPPORT = 0.40
SCORE_INDEPENDENCE = 0.25
SCORE_PURITY = 0.20
SCORE_PRECEDENCE = 0.15
SCORE_STATISTICAL = 0.05
MAX_CONFIDENCE = 0.85
MIN_CONFIDENCE = 0.05
CORRELATION_PENALTY = 0.10
CONTESTED_PENALTY = 0.05
MAX_CHAIN_STEPS = 8
SNIPPET_CHARS = 200

# The explanation is rendered as plain text, so light markdown emphasis that an
# LLM may still emit is flattened instead of being shown as literal asterisks.
_EMPHASIS = re.compile(r"(\*{1,3}|_{2,3})(?=\S)(.+?)(?<=\S)\1")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_BULLET = re.compile(r"^\s*[-*+]\s+", re.MULTILINE)


def plain_text(value: str) -> str:
    """Strip markdown emphasis, headings and bullet markers from free text."""
    text = _EMPHASIS.sub(r"\2", value)
    text = _HEADING.sub("", text)
    text = _BULLET.sub("", text)
    text = text.replace("`", "")
    return re.sub(r"[ \t]{2,}", " ", text).strip()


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
class _Statistical:
    """One statistical observation reduced to the fact it actually states.

    ``ids`` are the records the statistics cited: evidence IDs or source-record
    IDs. ``evidence`` narrows that to evidence IDs only, because a hypothesis may
    only cite evidence. Statistics over source records still count through the
    score, the rationale and the evidence chain.
    """

    key: str
    observation: Observation
    text: str
    supports: bool
    causal: bool
    metric: str | None = None
    direction: float | None = None
    evidence: list[str] = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        return list(self.observation.evidence_ids)

    @property
    def strength(self) -> float:
        return self.observation.strength if self.observation.strength is not None else 0.0

    def cite(self) -> str:
        return self.observation.id


@dataclass
class _QualityNote:
    """A data-quality statement from statistics, with the records it covers."""

    text: str
    ids: list[str] = field(default_factory=list)


@dataclass
class _Draft:
    key: str
    title: str
    supporting: list[str] = field(default_factory=list)
    contradicting: list[str] = field(default_factory=list)
    extra_missing: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    sources: int = 0
    precedence: bool = False
    sufficient: bool = False
    obvious: bool = False
    verdict: str = "open"
    score: float | None = None
    rationale: str | None = None
    rejection_reason: str | None = None
    statistical: list[_Statistical] = field(default_factory=list)

    @property
    def balance(self) -> int:
        return len(self.supporting) - len(self.contradicting)

    @property
    def quantitative_support(self) -> list[_Statistical]:
        """Statistical observations that count as causal support, not co-movement."""
        return [item for item in self.statistical if item.causal and item.supports]

    @property
    def correlations(self) -> list[_Statistical]:
        return [item for item in self.statistical if not item.causal]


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


def _dedupe_facts(facts: Sequence[_Statistical]) -> list[_Statistical]:
    """One fact per observation per hypothesis; keep statistical output order."""
    seen: set[tuple[str, bool]] = set()
    result: list[_Statistical] = []
    for fact in facts:
        identity = (fact.cite(), fact.supports)
        if identity not in seen:
            seen.add(identity)
            result.append(fact)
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


def _metric_families(metric: str) -> list[str]:
    """Map a statistical metric label onto the failure modes that own it."""
    text = metric.replace("~", " ").replace("_", " ")
    return [family.key for family in _FAMILIES if family.pattern.search(text)]


def _direction(observation: Observation) -> float | None:
    """-1/0/+1 from the numbers the statistics reported, never from prose."""
    if observation.value is None or observation.baseline is None:
        return None
    if observation.value > observation.baseline:
        return 1.0
    if observation.value < observation.baseline:
        return -1.0
    return 0.0


def _supports_from_direction(key: str, direction: float | None) -> bool:
    """A falling usage metric argues against saturation, not for it."""
    if direction is None:
        return True
    if key in _DIRECTIONAL or key == "configuration":
        return direction >= 0
    return True


def _metric_phrase(metric: str | None, component: str | None) -> str:
    label = (metric or "the affected metric").replace("~", " and ")
    return f"{label} on {component}" if component else label


def _direction_phrase(direction: float | None) -> str:
    if direction is None:
        return "an unexpected level"
    if direction > 0:
        return "a rise"
    if direction < 0:
        return "a fall"
    return "an unchanged level"


def _describe_statistical(fact: _Statistical, by_id: Mapping[str, Evidence]) -> str:
    """State what the statistics actually measured, with its ID and strength."""
    observation = fact.observation
    where = observation.evidence_ids[0] if observation.evidence_ids else None
    component = by_id[where].component if where in by_id else None
    metric = _metric_phrase(fact.metric, component)
    if not fact.causal:
        if "~" in (fact.metric or ""):
            return (f"{fact.cite()} reports a co-movement of strength {fact.strength:.2f} in "
                    f"{metric}; correlation does not show that this hypothesis is the cause.")
        return f"{fact.cite()} summarises {metric} as reference material, not as causal support."
    if observation.kind == "anomaly":
        return (f"{fact.cite()} reports {metric} outside its expected range "
                f"(strength {fact.strength:.2f}), which {fact.key} explains.")
    if fact.direction is None:
        return f"{fact.cite()} reports {metric} against a baseline, in line with {fact.key}."
    verdict = "supports" if fact.supports else "argues against"
    return (f"{fact.cite()} measures {_direction_phrase(fact.direction)} in {metric}, "
            f"which {verdict} this hypothesis.")


def _statistical_facts(observation: Observation, known_ids: set[str],
                       evidence_ids: set[str] | None = None) -> list[_Statistical]:
    """Reduce one statistical observation to the statements it can support.

    Statistics cite whichever records it read: evidence IDs or source-record IDs.
    Any cited record the request contains makes the measurement usable; only the
    evidence IDs among them can end up in a hypothesis.
    """
    citable = known_ids if evidence_ids is None else evidence_ids
    ids = [record_id for record_id in observation.evidence_ids if record_id in known_ids]
    if not ids or observation.kind == "data_quality":
        return []
    evidence = [record_id for record_id in observation.evidence_ids if record_id in citable]
    text = observation.description or observation.statement or ""

    def fact(key: str, supports: bool, causal: bool, metric: str | None = None,
             direction: float | None = None) -> _Statistical:
        return _Statistical(key, observation, text, supports, causal, metric, direction, evidence)

    metric = observation.metric or ""
    keys = _metric_families(metric) if metric else []
    if "~" in metric:
        # Co-movement only: cited as context, never counted as causal support.
        return [fact(key, True, False, metric) for key in keys]
    direction = _direction(observation)
    compared = observation.kind in ("temporal_order", "anomaly", "lag", "group_difference")
    if compared and keys:
        # A measured comparison decides the direction; the label only names the family.
        return [fact(key, _supports_from_direction(key, direction), True, metric, direction)
                for key in keys]
    if compared:
        # Either the metric label is unfamiliar or the comparison has no numbers:
        # fall back to the wording of the statement.
        assessment = _classify_text(text)
        return [fact(key, key in assessment.supporting, True, metric, direction)
                for key in sorted(assessment.supporting | assessment.contradicting)]
    if metric:
        # A descriptive summary has no comparison, so it is reference material.
        return [fact(key, True, False, metric) for key in keys]
    assessment = _classify_text(text)
    return [fact(key, key in assessment.supporting, True)
            for key in sorted(assessment.supporting | assessment.contradicting)]


def _observation_effects(observations: Sequence[Observation], known_ids: set[str],
                         evidence_ids: set[str]) -> tuple[dict[str, list[str]], dict[str, list[str]],
                                                          dict[str, list[_Statistical]],
                                                          list[_QualityNote]]:
    support, contradict = {}, {}
    facts: dict[str, list[_Statistical]] = {}
    quality: list[_QualityNote] = []
    for observation in observations:
        if observation.kind == "data_quality":
            note = observation.statement or observation.description
            if note:
                quality.append(_QualityNote(
                    note, [item for item in observation.evidence_ids if item in known_ids]))
            continue
        for fact in _statistical_facts(observation, known_ids, evidence_ids):
            if fact.causal:
                target = support if fact.supports else contradict
                target.setdefault(fact.key, []).extend(fact.evidence)
            facts.setdefault(fact.key, []).append(fact)
    return support, contradict, facts, quality


def _build_drafts(data: AnalysisData, observations: Sequence[Observation]) -> tuple[
        list[_Draft], datetime | None, str | None, dict[str, _Assessment], dict[str, Evidence],
        list[_QualityNote]]:
    by_id = {evidence.id: evidence for evidence in data.evidence}
    assessments = {evidence.id: _classify_text(evidence.observation) for evidence in data.evidence}
    impact_ids = sorted(
        (evidence.id for evidence in data.evidence if assessments[evidence.id].impact),
        key=lambda evidence_id: (by_id[evidence_id].timestamp, evidence_id),
    )
    onset = by_id[impact_ids[0]].timestamp if impact_ids else None
    onset_id = impact_ids[0] if impact_ids else None

    known_ids = set(by_id) | {record.id for source in data.sources for record in source.records}
    observation_support, observation_contradict, facts, quality_notes = _observation_effects(
        observations, known_ids, set(by_id)
    )

    keys = _candidate_keys(data, assessments,
                           set(observation_support) | set(observation_contradict))
    if not keys:
        return [], onset, onset_id, assessments, {}, quality_notes

    obvious_key = _obvious_family(data.symptoms)
    drafts: list[_Draft] = []
    for key in keys:
        relevant_text = " ".join(
            evidence.observation for evidence in data.evidence
            if key in assessments[evidence.id].supporting or key in assessments[evidence.id].contradicting
        )
        draft = _Draft(key=key, title=_title_for(key, relevant_text), obvious=key == obvious_key)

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
        draft.statistical = _dedupe_facts(facts.get(key, ()))
        drafts.append(draft)

    return drafts, onset, onset_id, assessments, by_id, quality_notes


def _evidence_signature(evidence: Evidence) -> tuple[str, str, str]:
    """Identify records that repeat the same fact from the same source and time."""
    text = " ".join((evidence.observation or "").lower().split())
    timestamp = evidence.timestamp.isoformat() if evidence.timestamp else ""
    return evidence.source, timestamp, text


def _unique_evidence_ids(ids: Sequence[str], by_id: Mapping[str, Evidence]) -> list[str]:
    """Collapse exact ingest duplicates so copied records cannot add weight."""
    seen: set[tuple[str, str, str]] = set()
    unique: list[str] = []
    for evidence_id in sorted(ids, key=lambda item: (by_id[item].timestamp, item)):
        signature = _evidence_signature(by_id[evidence_id])
        if signature in seen:
            continue
        seen.add(signature)
        unique.append(evidence_id)
    return unique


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
    draft.supporting = _unique_evidence_ids(draft.supporting, by_id)
    draft.contradicting = _unique_evidence_ids(draft.contradicting, by_id)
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


def _score(draft: _Draft) -> float:
    """Weighted count of what the evidence shows; never a fitted probability."""
    support = min(len(draft.supporting) / MIN_SUPPORTING_EVIDENCE, 1.0)
    independence = min(draft.sources / MIN_INDEPENDENT_SOURCES, 1.0)
    total = len(draft.supporting) + len(draft.contradicting)
    purity = len(draft.supporting) / total if total else 0.0
    value = (
        SCORE_SUPPORT * support
        + SCORE_INDEPENDENCE * independence
        + SCORE_PURITY * purity
        + SCORE_PRECEDENCE * float(draft.precedence)
        + SCORE_STATISTICAL * float(bool(draft.quantitative_support))
    )
    return round(min(value, 1.0), 2)


def _assign_verdicts(drafts: list[_Draft]) -> None:
    """A verdict needs the sufficiency rules, not only a favourable count."""
    for draft in drafts:
        draft.score = _score(draft)
        contradicted = (
            len(draft.contradicting) > len(draft.supporting)
            or (not draft.sufficient and len(draft.contradicting) > MIN_EVIDENCE_LEAD)
        )
        if contradicted:
            draft.verdict = "rejected"
            draft.rejection_reason = (
                f"{len(draft.contradicting)} evidence item(s) argue against this hypothesis "
                f"while only {len(draft.supporting)} support it"
            )
        elif draft.sufficient:
            draft.verdict = "confirmed"
        else:
            draft.verdict = "open"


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


def _rationale(draft: _Draft, by_id: Mapping[str, Evidence]) -> str:
    """Explain the score: human evidence first, then what statistics measured."""
    if draft.supporting:
        parts = [f"Supported by {_evidence_labels(draft.supporting, by_id)}"]
        if draft.sources:
            parts.append(f"from {draft.sources} independent source(s)")
    else:
        parts = ["No evidence item directly supports this hypothesis"]
    if draft.contradicting:
        parts.append(f"but contradicted by {_evidence_labels(draft.contradicting, by_id)}")
    sentences = ["; ".join(parts) + "."]
    sentences.extend(_describe_statistical(fact, by_id) for fact in draft.statistical)
    if draft.supporting and not draft.precedence:
        sentences.append("The supporting evidence does not precede the first recorded impact.")
    return " ".join(sentences)


def _uncertainty(draft: _Draft, quality: Sequence[_QualityNote]) -> list[str]:
    """Name what still limits the conclusion, including co-movement and data quality."""
    items: list[str] = []
    for fact in draft.correlations:
        if "~" in (fact.metric or ""):
            items.append(
                f"{fact.cite()} measures co-movement only (strength {fact.strength:.2f}); "
                f"it does not establish that this hypothesis caused the impact."
            )
        else:
            items.append(f"{fact.cite()} is descriptive reference material, not causal support.")
    if draft.contradicting:
        items.append(f"{len(draft.contradicting)} evidence item(s) contradict this hypothesis.")
    if draft.supporting:
        items.append(f"Only {len(draft.supporting)} evidence item(s) support this hypothesis.")
    if draft.supporting or draft.contradicting:
        items.extend(f"Data quality: {note.text}" for note in quality)
    if not items:
        items.append("No evidence item has been linked to this hypothesis yet.")
    return _dedupe(items)[:4]


def _evidence_chain(ordered: Sequence[_Draft], onset_id: str | None, by_id: Mapping[str, Evidence],
                    quality: Sequence[_QualityNote]) -> list[EvidenceStep]:
    """Chronological citation chain: impact, causes, statistics, then contradiction."""
    steps: list[tuple[datetime, str, list[str]]] = []
    if onset_id is not None:
        anchor = by_id[onset_id]
        steps.append((anchor.timestamp,
                      f"First recorded impact {onset_id} ({anchor.source}): "
                      f"{anchor.observation[:SNIPPET_CHARS]}",
                      [onset_id]))
    for draft in ordered[:2]:
        for evidence_id in draft.supporting:
            evidence = by_id[evidence_id]
            steps.append((evidence.timestamp,
                          f"{evidence_id} ({evidence.source}) supports \"{draft.title}\": "
                          f"{evidence.observation[:SNIPPET_CHARS]}",
                          [evidence_id]))
        for fact in draft.statistical:
            ids = [item for item in fact.ids if item in by_id]
            if ids:
                steps.append((by_id[ids[0]].timestamp, _describe_statistical(fact, by_id), ids))
        for evidence_id in draft.contradicting:
            evidence = by_id[evidence_id]
            steps.append((evidence.timestamp,
                          f"{evidence_id} ({evidence.source}) argues against \"{draft.title}\": "
                          f"{evidence.observation[:SNIPPET_CHARS]}",
                          [evidence_id]))
    for note in quality:
        ids = [item for item in note.ids if item in by_id]
        if ids:
            steps.append((by_id[ids[0]].timestamp, f"Data quality caveat: {note.text[:SNIPPET_CHARS]}", ids))

    result: list[EvidenceStep] = []
    seen: set[tuple[str, ...]] = set()
    for _, statement, ids in sorted(steps, key=lambda item: (item[0], item[2])):
        identity = tuple(ids)
        if identity in seen:
            continue
        seen.add(identity)
        result.append(EvidenceStep(step=len(result) + 1, statement=statement, evidence_ids=ids))
        if len(result) >= MAX_CHAIN_STEPS:
            break
    return result


def _confidence(draft: _Draft) -> float:
    """Discount the heuristic score for co-movement and unresolved contradiction."""
    value = draft.score or 0.0
    value -= CORRELATION_PENALTY * float(bool(draft.correlations))
    value -= CONTESTED_PENALTY * float(bool(draft.contradicting))
    return round(min(max(value, MIN_CONFIDENCE), MAX_CONFIDENCE), 2)


def _learned_confidence(result: DiagnosisResult, data: AnalysisData,
                        observations: Sequence[Observation] | None) -> DiagnosisResult:
    """Replace only the winning confidence when the optional model is usable."""
    if result.status != "completed":
        return result
    try:
        from scripts import ml_model

        if not ml_model.available():
            return result
        confidence = ml_model.confidence_for_result(result, data, observations or ())
    except Exception:
        logger.warning("Learned confidence unavailable; using rule score", exc_info=True)
        return result
    if confidence is None:
        return result
    return result.model_copy(update={"confidence": confidence})


def _llm_conclusion(result: DiagnosisResult, data: AnalysisData,
                    observations: Sequence[Observation] | None,
                    client: LlmClient | None,
                    confidence_basis: str | None = None) -> DiagnosisResult:
    client = client if client is not None else get_llm_client()
    if client.name == "stub":
        return result

    cited_ids = {
        evidence_id
        for observation in observations or ()
        for evidence_id in observation.evidence_ids
    }
    cited_ids.update(
        evidence_id
        for hypothesis in result.hypotheses
        for evidence_id in (*hypothesis.supporting_evidence_ids,
                            *hypothesis.contradicting_evidence_ids)
    )
    evidence = [
        {
            "id": item.id,
            "source": item.source,
            "component": item.component,
            "timestamp": item.timestamp.isoformat(),
            "observation": item.observation[:200],
        }
        for item in data.evidence
        if item.id in cited_ids
    ][:10]
    records = [
        {
            "id": record.id,
            "source": source.id,
            "timestamp": record.timestamp.isoformat(),
            "values": record.model_extra or {},
        }
        for source in data.sources
        for record in source.records
        if record.id in cited_ids
    ][:10]
    # Keep the optional prompt small enough for hosted models: observation
    # citations can list hundreds of record IDs and repeated prose, which
    # otherwise triggers provider input-token limits. The rule result itself is
    # never truncated.
    statistical = []
    related = [item for item in (observations or ()) if re.fullmatch(r'[PE]\d+', item.id)]
    other = [item for item in (observations or ()) if not re.fullmatch(r'[PE]\d+', item.id)]
    context_observations = [*related[:4], *other[:6]] if related else other[:10]
    for item in context_observations:
        payload = item.model_dump(mode="json", by_alias=True, exclude_none=True)
        payload["evidenceIds"] = payload.get("evidenceIds", [])[:3]
        for key in ("description", "statement"):
            if payload.get(key):
                payload[key] = payload[key][:450 if item in related else 200]
        statistical.append(payload)
    context = {
        "incidentId": result.incident_id,
        "status": result.status,
        "ruleSelectedConclusion": result.root_cause,
        "confidence": result.confidence,
        "confidenceBasis": confidence_basis or (
            "deterministic rule score; optional ML confidence is trained on simulated labels"),
        "ruleExplanation": result.explanation[:1000],
        "hypotheses": [
            {
                "title": item.title,
                "verdict": item.verdict,
                "score": item.score,
                "rationale": (item.rationale or "")[:300],
                "supportingEvidenceIds": item.supporting_evidence_ids,
                "contradictingEvidenceIds": item.contradicting_evidence_ids,
            }
            for item in result.hypotheses
        ],
        "statisticalObservations": statistical,
        "evidence": evidence,
        "sourceRecords": records,
        "uncertainty": result.uncertainty,
    }
    try:
        conclusion = client.explain(context).strip()
    except Exception as error:
        logger.warning("LLM conclusion unavailable; using the rule explanation (errorType=%s)",
                       type(error).__name__)
        return result
    if not conclusion:
        return result
    return result.model_copy(update={"explanation": plain_text(conclusion)[:2000],
        "meta": ResultMeta(mode="live", llm=client.name, generated_at=datetime.now(timezone.utc))})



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
        parts.append("No timestamped impact evidence, so event order is unconfirmed.")
    if top.contradicting:
        parts.append(f"It is contradicted by {_evidence_labels(top.contradicting, by_id)}.")
    alternative = _alternative_note(ordered, by_id)
    if alternative:
        parts.append(alternative)
    if top.statistical:
        parts.append(" ".join(_describe_statistical(fact, by_id) for fact in top.statistical))
    if ai_used:
        parts.append("An external review contributed validated evidence links.")
    parts.append(
        f"Score {top.score:.2f}/1.00 on support, independence, purity and precedence. Deterministic heuristic "
        "comparison, not a statistically calibrated probability; correlation does not prove causation."
    )
    if top.missing:
        parts.append(f"Still required: {'; '.join(top.missing[:2])}.")
    return " ".join(parts)


def _explain_insufficient(ordered: Sequence[_Draft], onset_id: str | None, ambiguous: bool,
                          by_id: Mapping[str, Evidence], quality: Sequence[_QualityNote] = ()) -> str:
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
            "Two hypotheses have an equally strong evidence balance (H1 and H2), so the evidence does not distinguish them."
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
    statistical = [fact for draft in ordered[:1] for fact in draft.statistical]
    if statistical:
        parts.append(" ".join(_describe_statistical(fact, by_id) for fact in statistical))
    if quality:
        parts.append("Data quality limits: " + "; ".join(note.text for note in quality[:2]) + ".")
    parts.append(
        "Deterministic heuristic assessment, not a statistically calibrated probability; "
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
    known_records = known_ids | {record.id for source in data.sources for record in source.records}
    chain_refs = {ref for step in result.evidence_chain for ref in step.evidence_ids}
    unknown_chain = chain_refs - known_records
    if unknown_chain:
        raise ValueError(
            "The evidence chain cites records that are not in the request: "
            f"{', '.join(sorted(unknown_chain))}"
        )
    if result.status == "completed":
        if not result.root_cause:
            raise ValueError("A completed diagnosis requires a rootCause")
        if result.root_cause not in titles:
            raise ValueError("rootCause must name one of the reported hypotheses")
    elif result.root_cause is not None:
        raise ValueError("An insufficient_data diagnosis must not report a rootCause")
    return result


def is_finance_input(data: AnalysisData) -> bool:
    """Recognize supported finance event semantics rather than the presence of any table."""
    for source in data.sources:
        for record in source.records:
            row = record.model_dump(mode="python", by_alias=True)
            if (row.get("type") in ("account_closed", "card_payment")
                    or row.get("template") == "payment_declined"
                    or row.get("component") == "payment-gateway"
                    or row.get("topic") == "better_rate_elsewhere"):
                return True
    return False


def _dataset_sources(data: AnalysisData) -> list[Any]:
    return [source for source in data.sources
            if (source.description or "").startswith("dataset:")]


def _dataset_target(sources: Sequence[Any]) -> str | None:
    for source in sources:
        value = dataset_metadata(source).get('target', '').strip()
        if value and value != 'none':
            return value
    return None


def generic_input(data: AnalysisData) -> AnalysisData:
    """Expose structured non-finance records to the generic engine with their original IDs."""
    if not data.sources:
        return data
    evidence = list(data.evidence)
    for source in data.sources:
        for record in source.records:
            values = record.model_extra or {}
            text = values.get("observation") or values.get("description") or values.get("message")
            if not isinstance(text, str) or not text.strip():
                text = "; ".join(f"{key}: {value}" for key, value in values.items() if value is not None)
            evidence.append(Evidence(id=record.id, source=source.id, timestamp=record.timestamp,
                component=str(values["component"]) if values.get("component") else None,
                observation=text or "No descriptive observation was provided for this record"))
    return data.model_copy(update={"sources": [], "evidence": evidence})


def run(data: AnalysisData, observations: Sequence[Observation] | None = None,
        ai_review: AiReview | None = None, *, use_ml: bool = True,
        use_llm: bool | None = None,
        llm_client: LlmClient | None = None) -> DiagnosisResult:
    """Compare candidate hypotheses for the supplied incident data."""
    if use_llm is None:
        use_llm = use_ml
    if is_finance_input(data) and not _dataset_sources(data):
        from .finance import run as diagnose_finance
        result = diagnose_finance(data)
        if use_ml:
            result = _learned_confidence(result, data, observations)
        return _llm_conclusion(result, data, observations, llm_client) if use_llm else result
    dataset_sources = _dataset_sources(data)
    if dataset_sources:
        target = _dataset_target(dataset_sources)
        data = generic_input(data)
        from .dataset_diagnosis import run as diagnose_dataset
        result = diagnose_dataset(data, dataset_sources, observations, target)
        result = result.model_copy(update={"meta": ResultMeta(
            mode="live", llm="none", generated_at=datetime.now(timezone.utc))})
        result = validate_result(result, data)
        return (_llm_conclusion(
            result, data, observations, llm_client,
            confidence_basis="no calibrated confidence available; hypothesis scores are absolute effect sizes; "
                              "permutation p values are randomization checks, not prediction accuracy")
            if use_llm else result)
    structured_generic = bool(data.sources)
    data = generic_input(data)
    drafts, onset, onset_id, _, by_id, quality = _build_drafts(data, observations or ())
    ai_used = _apply_review(drafts, data, ai_review)
    for draft in drafts:
        _finalize(draft, onset, by_id)
    _assign_verdicts(drafts)

    ordered = sorted(drafts, key=_order_key)
    sufficient = [draft for draft in ordered if draft.sufficient]
    ambiguous = len(sufficient) > 1 and _tie_key(sufficient[0]) == _tie_key(sufficient[1])
    completed = bool(sufficient) and not ambiguous
    top = ordered[0] if ordered else None

    hypotheses = [
        Hypothesis(
            id=f"H{index}",
            title=draft.title,
            obvious=draft.obvious,
            verdict=draft.verdict,
            score=draft.score,
            rationale=_rationale(draft, by_id),
            rejection_reason=draft.rejection_reason,
            supporting_evidence_ids=draft.supporting,
            contradicting_evidence_ids=draft.contradicting,
            missing_information=draft.missing,
        )
        for index, draft in enumerate(ordered, start=1)
    ]
    chain = _evidence_chain(ordered, onset_id, by_id, quality)
    uncertainty = _uncertainty(top, quality) if top is not None else []
    uncertainty = _dedupe([*uncertainty, *(f"Data quality: {note.text}" for note in quality)])[:5]

    if completed and top is not None:
        explanation = _explain_completed(top, ordered, onset_id, by_id, ai_used)
        result = DiagnosisResult(
            incident_id=data.incident_id,
            status="completed",
            root_cause=top.title,
            hypotheses=hypotheses,
            explanation=explanation,
            root_cause_hypothesis_id="H1",
            confidence=_confidence(top),
            evidence_chain=chain,
            uncertainty=uncertainty,
        )
    else:
        explanation = _explain_insufficient(ordered, onset_id, ambiguous, by_id, quality)
        result = DiagnosisResult(
            incident_id=data.incident_id,
            status="insufficient_data",
            root_cause=None,
            hypotheses=hypotheses,
            explanation=explanation,
            evidence_chain=chain,
            uncertainty=uncertainty,
        )
    if structured_generic:
        result = result.model_copy(update={"uncertainty": [*result.uncertainty,
            "Non-finance source records were routed to the generic IT-operations engine; unsupported event semantics may require a domain adapter."]})
    result = result.model_copy(update={"meta": ResultMeta(mode="live", llm="none", generated_at=datetime.now(timezone.utc))})
    result = validate_result(result, data)
    if use_ml:
        result = _learned_confidence(result, data, observations)
    return _llm_conclusion(result, data, observations, llm_client) if use_llm else result
