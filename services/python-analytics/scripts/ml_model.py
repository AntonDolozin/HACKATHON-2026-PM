"""EXPERIMENTAL, OPT-IN. Independent accuracy and calibration are not established.

Learned probability companion for :mod:`scripts.prediction`.

Why a gradient-boosted tree over (hypothesis, case) pairs
---------------------------------------------------------
The diagnosis task is *small-n tabular ranking of a handful of candidates*: per
request there are 2-6 hypotheses described by a dozen counting/boolean features.
Gradient-boosted decision trees are the right inductive bias for that shape and
are the reason this module uses ``HistGradientBoostingClassifier`` rather than a
neural network:

* a PyTorch MLP would have far more parameters than this dataset has rows, so it
  would memorise instead of generalise, and it would add an ~800 MB dependency to
  a ``python:3.13-slim`` image that currently installs 19 packages;
* trees need no feature scaling, tolerate mixed boolean/count features, and fit
  in ~1 s on CPU, so the model can be retrained inside a test;
* ``predict_proba`` yields the bounded ``[0, 1]`` value that the contract's
  ``confidence`` field requires, and it is a smooth function where the rule
  engine is a step function.

What the model predicts
-----------------------
For every hypothesis in a generated case it predicts whether the hypothesis'
family matches the cause chosen by the synthetic generator. Runtime confidence
is the learned score of the winner already selected by the rules. The model
does not choose a different winner or change a verdict.

What it is *not*
----------------
This is **an experimental synthetic-data companion, not a validated model of
real incidents.** The repository has no table of resolved incidents with
human-confirmed causes. The generator supplies cause labels; the deterministic
engine supplies candidate hypotheses and features. Cross-validation on these
generated pairs does not establish independent accuracy or calibration. The
model can adjust confidence only; rule thresholds and tie resolution stay
unchanged. Human-confirmed outcomes would be needed for real-world evaluation.

Usage
-----
    from scripts.ml_model import predict, confidence, train

    result = prediction.run(data, observations)
    probabilities = predict(data, observations)      # {hypothesis_id: P(confirmed)}
    value = confidence(data, observations)           # winner's P, None if insufficient

Every prediction reuses :func:`scripts.prediction.run`, so this module cannot
contradict the contract: it adds a probability, it never rewrites a verdict, a
citation or a status. When scikit-learn is not installed ``available()`` reports
``False`` and the diagnosis service keeps working unchanged.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Sequence

from analytics_service.models import AnalysisData, Evidence
from analytics_service.models.results import DiagnosisResult, Hypothesis, Observation

logger = logging.getLogger(__name__)

MODEL_NAME = "HistGradientBoostingClassifier"
MODEL_VERSION = "1"
DEFAULT_SAMPLES = 1200
DEFAULT_SEED = 0
PROBABILITY_FLOOR = 0.01
PROBABILITY_CEILING = 0.99

# Observation kinds that compare a measured value against a baseline, so the
# direction they state is usable as causal evidence. Mirrors prediction.py.
COMPARISON_KINDS = frozenset({"temporal_order", "anomaly", "lag", "group_difference"})

_BASE_FEATURES = (
    "n_supporting",
    "n_contradicting",
    "balance",
    "purity",
    "n_sources",
    "has_precedence",
    "is_obvious",
    "rule_score",
    "n_missing",
    "has_quantitative_support",
    "n_correlations",
    "max_correlation_strength",
    "rank",
    "case_n_hypotheses",
    "case_n_evidence",
    "case_n_observations",
    "case_n_quality_notes",
)


def available() -> bool:
    """True when scikit-learn can be imported."""
    try:
        import sklearn  # noqa: F401
    except ImportError:
        return False
    return True


def _require_sklearn() -> None:
    try:
        import sklearn  # noqa: F401
    except ImportError as error:  # pragma: no cover - exercised only without the extra
        raise RuntimeError(
            "scripts.ml_model needs the optional ML extra: "
            "pip install 'scikit-learn>=1.5,<2' (uv sync --extra ml)"
        ) from error


def _engine():
    """The rule engine, imported lazily so the service never needs a cycle.

    This companion module reads the engine's own vocabulary (impact detection and
    the failure-mode titles) instead of duplicating those lists, so the features
    stay aligned with the rules they distil.
    """
    from scripts import prediction

    return prediction


def family_keys() -> tuple[str, ...]:
    """Failure-mode keys in the engine's canonical order."""
    return tuple(_engine()._FAMILY_BY_KEY)


def feature_names() -> tuple[str, ...]:
    return _BASE_FEATURES + tuple(f"family_{key}" for key in family_keys())


def family_of(title: str) -> str | None:
    """Map a hypothesis title back onto its failure mode."""
    families = _engine()._FAMILY_BY_KEY
    for key, family in families.items():
        if title == family.title:
            return key
    lowered = title.lower()
    for key, family in families.items():
        if family.title.lower() in lowered:
            return key
    # The engine specializes configuration titles for retries and deployments.
    # Reuse that naming rule so features and synthetic labels keep the same family.
    for key in families:
        if _engine()._title_for(key, title).lower() == lowered:
            return key
    return None


def _onset(data: AnalysisData) -> datetime | None:
    """Timestamp of the first evidence item the engine reads as an impact."""
    classify = _engine()._classify_text
    impacts = [item for item in data.evidence if classify(item.observation).impact]
    if not impacts:
        return None
    return min(item.timestamp for item in impacts)


def fact_kind(observation: Observation) -> str:
    """Classify an observation the same way the engine does: causal, co-movement, or neither."""
    if observation.kind == "data_quality":
        return "descriptive"
    if "~" in (observation.metric or ""):
        return "correlation"
    if observation.kind in COMPARISON_KINDS:
        return "quantitative"
    return "descriptive"


def _statistics_for(supporting: Sequence[str],
                    observations: Sequence[Observation]) -> tuple[bool, int, float]:
    """(has causal measurement, correlation count, strongest correlation)."""
    cited = set(supporting)
    quantitative = False
    correlations: list[float] = []
    for observation in observations:
        if not cited.intersection(observation.evidence_ids):
            continue
        kind = fact_kind(observation)
        if kind == "quantitative":
            quantitative = True
        elif kind == "correlation":
            correlations.append(observation.strength or 0.0)
    return quantitative, len(correlations), (max(correlations) if correlations else 0.0)


@dataclass(frozen=True)
class CaseContext:
    """Per-case values every hypothesis feature row shares."""

    n_hypotheses: int
    n_evidence: int
    n_observations: int
    n_quality_notes: int
    onset: datetime | None


def case_context(data: AnalysisData, observations: Sequence[Observation]) -> CaseContext:
    return CaseContext(
        n_hypotheses=0,
        n_evidence=len(data.evidence),
        n_observations=len(observations),
        n_quality_notes=sum(1 for item in observations if item.kind == "data_quality"),
        onset=_onset(data),
    )


def hypothesis_features(hypothesis: Hypothesis, rank: int, context: CaseContext,
                        by_id: dict[str, Evidence],
                        observations: Sequence[Observation] = ()) -> list[float]:
    """One feature row for one hypothesis, in :func:`feature_names` order."""
    supporting = list(hypothesis.supporting_evidence_ids)
    contradicting = list(hypothesis.contradicting_evidence_ids)
    total = len(supporting) + len(contradicting)
    sources = len({by_id[item].source for item in supporting if item in by_id})
    precedence = (
        context.onset is not None
        and any(by_id[item].timestamp <= context.onset for item in supporting if item in by_id)
    )
    quantitative, correlations, strongest = _statistics_for(supporting, observations)
    key = family_of(hypothesis.title)

    row = [
        float(len(supporting)),
        float(len(contradicting)),
        float(len(supporting) - len(contradicting)),
        (len(supporting) / total) if total else 0.0,
        float(sources),
        float(precedence),
        float(hypothesis.obvious),
        float(hypothesis.score or 0.0),
        float(len(hypothesis.missing_information)),
        float(quantitative),
        float(correlations),
        float(strongest),
        float(rank),
        float(context.n_hypotheses),
        float(context.n_evidence),
        float(context.n_observations),
        float(context.n_quality_notes),
    ]
    row.extend(1.0 if key == candidate else 0.0 for candidate in family_keys())
    return row


def case_rows(result: DiagnosisResult, data: AnalysisData,
              observations: Sequence[Observation] = ()) -> list[list[float]]:
    """Feature matrix for every hypothesis of an already-computed diagnosis."""
    by_id = {item.id: item for item in data.evidence}
    context = case_context(data, observations)
    context = CaseContext(
        n_hypotheses=len(result.hypotheses),
        n_evidence=context.n_evidence,
        n_observations=context.n_observations,
        n_quality_notes=context.n_quality_notes,
        onset=context.onset,
    )
    return [
        hypothesis_features(hypothesis, rank, context, by_id, observations)
        for rank, hypothesis in enumerate(result.hypotheses)
    ]


def build_model(seed: int = DEFAULT_SEED):
    """The estimator itself, configured for a few hundred rows of counting features."""
    _require_sklearn()
    from sklearn.ensemble import HistGradientBoostingClassifier

    return HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.08,
        max_leaf_nodes=15,
        min_samples_leaf=20,
        l2_regularization=1.0,
        class_weight="balanced",
        random_state=seed,
    )


# --- label generation -------------------------------------------------------
# The repository holds no table of resolved incidents, so the training signal has
# to come from somewhere else. Labelling with the rule engine's own verdict would
# be circular: the features include ``rule_score``, so the model would learn a
# threshold on one of its own inputs (verified: cv_accuracy 1.0, probabilities
# collapsing to 0.01/0.99, which is strictly worse than the rules). Instead each
# incident is *simulated* from a latent cause that is known because it was drawn,
# and the observable evidence is a noisy function of it. The model therefore
# learns P(cause | observable evidence) - something the rule engine cannot state,
# because the rules never see the ground truth. Swapping this generator for real
# confirmed outcomes is the only change needed to make the model genuinely
# empirical; the features and estimator stay exactly the same.

_SUPPORTING_PROSE: dict[str, tuple[str, ...]] = {
    "traffic": (
        "inbound request rate increased from 100 to 900 requests per second",
        "traffic rose to four times the baseline throughput",
        "concurrent users grew past the documented capacity of the pool",
    ),
    "configuration": (
        "retry limit changed from 2 to 20",
        "deployment released a new timeout setting for the service",
        "feature flag rollout enabled a new retry policy",
    ),
    "dependency": (
        "downstream database latency increased to 800 ms",
        "connection pool to the downstream cache was exhausted",
        "slow query on the database blocked the queue consumer",
    ),
    "resource": (
        "cpu usage increased to 95 % on the pod",
        "memory usage rose above 90 % and the heap saturated",
        "thread pool saturates and the disk i/o queue grows",
    ),
    "network": (
        "packet loss increased to 12 % on the network link",
        "dns resolution failed with tcp timeouts",
        "firewall routing dropped packets to the cluster",
    ),
    "data": (
        "batch job data volume doubled overnight",
        "queue backlog for the dataset grew to two million messages",
        "cache miss rate rose after the index backfill",
    ),
}

_CONTRADICTING_PROSE: dict[str, tuple[str, ...]] = {
    "traffic": (
        "inbound traffic stayed at 100 requests per second with no load increase",
        "request rate was unchanged and throughput remained flat",
    ),
    "configuration": (
        "the setting was rolled back and reverted before the incident",
        "no deployment was released during the window",
    ),
    "dependency": (
        "database latency remained stable at five milliseconds",
        "the downstream cache responded normally with no errors",
    ),
    "resource": (
        "cpu usage was not elevated and memory remained flat",
        "the thread pool stayed normal with plenty of headroom",
    ),
    "network": (
        "no packet loss was observed and the network stayed normal",
        "dns resolution was unchanged throughout the window",
    ),
    "data": (
        "batch data volume remained unchanged",
        "cache miss rate stayed flat with no backlog",
    ),
}

# Decoys: plausible but non-causal prose, so the evidence stream is noisy.
_DECOY_PROSE: tuple[str, ...] = (
    "a routine certificate rotation completed with no errors",
    "a scheduled backup finished within its normal window",
    "the on-call engineer acknowledged the alert",
    "a dashboard panel was refreshed by the operator",
    "an unrelated service restarted during a rolling maintenance",
)

_SOURCES = ("service-metrics", "application-logs", "deploy-history", "apm-traces",
            "infra-monitoring", "support-tickets")
_SYMPTOMS = (
    "Response time increased after 12:00 UTC",
    "Error rate increased in the public API",
    "Users report timeouts and 5xx responses",
    "p99 latency degraded for the checkout service",
)
_COMPONENTS = ("api", "worker", "gateway", "checkout")
_BASE_TIME = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


@dataclass(frozen=True)
class SimulatedCase:
    """A generated incident plus the latent cause the model is trained against."""

    data: AnalysisData
    observations: tuple[Observation, ...]
    cause: str


def _generate_case(rng: random.Random) -> SimulatedCase:
    """Simulate an incident whose true cause is known because it was drawn.

    Observable evidence is a noisy, partial function of that latent cause: some
    observations are missing, some are decoys from unrelated families, and the
    reported symptom is deliberately generic so it cannot identify the cause by
    itself. That ambiguity is what gives the model a distribution to estimate.
    """
    keys = list(_SUPPORTING_PROSE)
    cause = rng.choice(keys)
    evidence: list[Evidence] = []
    clock = _BASE_TIME + timedelta(minutes=rng.randint(0, 5))

    def add(text: str, source: str | None = None, component: str | None = None) -> None:
        nonlocal clock
        clock += timedelta(minutes=rng.randint(1, 4))
        evidence.append(Evidence(
            id=f"E{len(evidence) + 1}",
            source=source or rng.choice(_SOURCES),
            timestamp=clock,
            component=component or rng.choice(_COMPONENTS),
            observation=text,
        ))

    # Direct evidence of the true cause, before the impact so it can precede it.
    for _ in range(rng.randint(0, 3)):
        add(rng.choice(_SUPPORTING_PROSE[cause]))
    # Evidence that actively argues against the true cause (a red herring in the
    # labels, which is what makes perfect accuracy the wrong outcome to want).
    for _ in range(rng.randint(0, 1) if rng.random() < 0.25 else 0):
        add(rng.choice(_CONTRADICTING_PROSE[cause]))
    # The impact itself, from an independent source.
    add(rng.choice(_SYMPTOMS))
    # Noise: decoys, plus supporting-sounding prose from families that are not the cause.
    for _ in range(rng.randint(0, 2)):
        add(rng.choice(_DECOY_PROSE))
    for _ in range(rng.randint(0, 2)):
        other = rng.choice([key for key in keys if key != cause])
        add(rng.choice(_SUPPORTING_PROSE[other]))

    # Keep the generated case contract-valid: IDs must be unique.
    data = AnalysisData(
        incident_id="INC-ML",
        title="Simulated incident",
        symptoms=[rng.choice(_SYMPTOMS)],
        evidence=evidence,
    )

    observations: list[Observation] = []
    # A quantitative comparison about the true cause's metric, direction noisy.
    if evidence and rng.random() < 0.5:
        metric = {
            "traffic": "request rate",
            "configuration": "retry rate",
            "dependency": "downstream latency",
            "resource": "cpu usage",
            "network": "packet loss",
            "data": "queue backlog",
        }[cause]
        confirming = rng.random() < 0.7  # imperfect signal, not a rule
        observations.append(Observation(
            id="O1",
            kind="temporal_order" if rng.random() < 0.7 else "anomaly",
            metric=metric,
            value=95.0 if confirming else 8.0,
            baseline=40.0 if confirming else 90.0,
            strength=round(rng.uniform(0.3, 0.99), 2),
            description=f"{metric} compared against its baseline",
            evidence_ids=[item.id for item in evidence[:2]],
        ))
    # Co-movement: never causal, included so the model sees its effect.
    if len(evidence) >= 2 and rng.random() < 0.35:
        observations.append(Observation(
            id=f"O{len(observations) + 1}",
            description="cpu usage~request rate co-movement",
            metric="cpu usage~request rate",
            value=round(rng.uniform(-0.9, 0.99), 2),
            strength=round(rng.uniform(0.0, 0.99), 2),
            evidence_ids=[item.id for item in evidence[:2]],
        ))
    if rng.random() < 0.2 and len(evidence) >= 2:
        observations.append(Observation(
            id=f"O{len(observations) + 1}",
            kind="data_quality",
            description="Missing optional values in cpu and memory metrics",
            evidence_ids=[item.id for item in evidence[:2]],
        ))
    return SimulatedCase(data, tuple(observations), cause)


def build_dataset(samples: int = DEFAULT_SAMPLES,
                  seed: int = DEFAULT_SEED, *, with_groups: bool = False):
    """Simulated data labelled by the latent cause, not by the rule engine.

    A hypothesis is positive when its failure mode is the cause drawn for the
    case. Cases where the engine produced no hypothesis for the true cause are
    dropped, because they carry no learnable pair.
    """
    from scripts import prediction

    rng = random.Random(seed)
    rows: list[list[float]] = []
    labels: list[int] = []
    groups: list[int] = []
    for case_id in range(samples):
        case = _generate_case(rng)
        try:
            result = prediction.run(case.data, case.observations, use_ml=False)
        except ValueError:  # A simulated case the contract rejects teaches nothing.
            continue
        for hypothesis, row in zip(result.hypotheses,
                                   case_rows(result, case.data, case.observations)):
            rows.append(row)
            labels.append(1 if family_of(hypothesis.title) == case.cause else 0)
            groups.append(case_id)
    return (rows, labels, groups) if with_groups else (rows, labels)


def train(samples: int = DEFAULT_SAMPLES, seed: int = DEFAULT_SEED):
    """Fit the classifier on synthetic data and return ``(model, metrics)``."""
    _require_sklearn()
    from sklearn.metrics import brier_score_loss, roc_auc_score
    from sklearn.model_selection import cross_val_predict, GroupKFold

    rows, labels, groups = build_dataset(samples, seed, with_groups=True)
    if len(set(labels)) < 2:
        raise RuntimeError("Training data contains a single class; increase --samples")

    model = build_model(seed)
    folds = min(5, len(set(groups)))
    if folds < 2:
        raise RuntimeError('At least two independent cases are required for grouped validation')
    probabilities = cross_val_predict(model, rows, labels, groups=groups,
                                     cv=GroupKFold(n_splits=folds), method="predict_proba")[:, 1]
    predicted = [1 if value >= 0.5 else 0 for value in probabilities]
    accuracy = sum(int(p == y) for p, y in zip(predicted, labels)) / len(labels)
    metrics = {
        "model": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "rows": len(rows),
        "positive_rate": round(sum(labels) / len(labels), 3),
        "cv_accuracy": round(accuracy, 3),
        "cv_roc_auc": round(float(roc_auc_score(labels, probabilities)), 3),
        "cv_brier": round(float(brier_score_loss(labels, probabilities)), 3),
        "features": len(feature_names()),
        "seed": seed,
        "cv_split": "GroupKFold by generated case",
        "cases": len(set(groups)),
        "training_data": "synthetic incidents; not real-dataset prediction accuracy",
    }
    model.fit(rows, labels)
    return model, metrics


@lru_cache(maxsize=1)
def _default_model():
    model, metrics = train()
    logger.info("Trained %s on %s distilled rows (cv_accuracy=%s)",
                metrics["model"], metrics["rows"], metrics["cv_accuracy"])
    return model, metrics


def training_metrics() -> dict[str, Any]:
    return dict(_default_model()[1])


def save(path: str | Path) -> Path:
    """Persist the fitted model so a deployment does not retrain per process."""
    import joblib

    model, _ = _default_model()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "version": MODEL_VERSION, "features": feature_names()}, target)
    return target


def load(path: str | Path):
    """Load a fitted model, refusing an artifact whose feature layout has drifted."""
    import joblib

    payload = joblib.load(Path(path))
    if tuple(payload["features"]) != feature_names():
        raise ValueError("Saved model was trained on a different feature layout; retrain it")
    return payload["model"]


def predict(data: AnalysisData, observations: Sequence[Observation] = (),
            model=None) -> dict[str, float]:
    """``{hypothesis_id: P(confirmed)}`` for an incident, via the rule engine first."""
    from scripts import prediction

    fitted = model if model is not None else _default_model()[0]
    result = prediction.run(data, list(observations) or None, use_ml=False)
    if not result.hypotheses:
        return {}
    rows = case_rows(result, data, observations)
    probabilities = fitted.predict_proba(rows)[:, 1]
    return {
        hypothesis.id: round(min(max(float(value), PROBABILITY_FLOOR), PROBABILITY_CEILING), 4)
        for hypothesis, value in zip(result.hypotheses, probabilities)
    }


def confidence(data: AnalysisData, observations: Sequence[Observation] = (),
               model=None) -> float | None:
    """Probability of the confirmed winner, or ``None`` when no cause is claimed."""
    from scripts import prediction

    result = prediction.run(data, list(observations) or None, use_ml=False)
    return confidence_for_result(result, data, observations, model)


def confidence_for_result(result: DiagnosisResult, data: AnalysisData,
                          observations: Sequence[Observation] = (), model=None) -> float | None:
    """Score an existing rule result without recursively running prediction."""
    if result.status != "completed" or result.root_cause_hypothesis_id is None:
        return None
    winner = next(
        (item for item in result.hypotheses if item.id == result.root_cause_hypothesis_id),
        None,
    )
    if winner is None or family_of(winner.title) is None:
        return None

    fitted = model if model is not None else _default_model()[0]
    rows = case_rows(result, data, observations)
    for hypothesis, row in zip(result.hypotheses, rows):
        if hypothesis.id == result.root_cause_hypothesis_id:
            value = float(fitted.predict_proba([row])[:, 1][0])
            return round(min(max(value, PROBABILITY_FLOOR), PROBABILITY_CEILING), 4)
    return None


def main() -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Train the distilled diagnosis ranker.")
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--save", type=Path, default=None,
                        help="Write the fitted model here (joblib).")
    arguments = parser.parse_args()

    if not available():
        print("scikit-learn is not installed; run: uv sync --extra ml")
        return 1
    model, metrics = train(arguments.samples, arguments.seed)
    print(json.dumps(metrics, indent=2))
    if arguments.save is not None:
        import joblib

        arguments.save.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": model, "version": MODEL_VERSION, "features": feature_names()},
                    arguments.save)
        print(f"Saved model to {arguments.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
