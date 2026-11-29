"""Descriptive associations with a family-wise permutation safeguard.

Scores are effect sizes, never calibrated confidence or predictive accuracy.
This module does not fit a predictor or infer causes.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import math
import numpy as np
import pandas as pd
from analytics_service.dataset_catalog import detect_target, MAX_TARGET_CLASSES
from analytics_service.tabular import normalize, numeric_values, is_numeric, target_kind, dataset_metadata, is_calendar_context, outcome_linked_fields, binary_values
from analytics_service.models import AnalysisData
from analytics_service.models.request import Source
from analytics_service.models.results import DiagnosisResult, EvidenceStep, Hypothesis, ResultMeta

MIN_ROWS, MIN_EFFECT, CONFIRM_EFFECT = 30, .20, .30
MIN_GROUP, MAX_HYPOTHESES, MAX_SUPPORT = 5, 3, 8
PERMUTATIONS, ALPHA = 499, .05


@dataclass(frozen=True)
class _Finding:
    feature: str
    target: str
    effect: float
    kind: str
    rows: int
    direction: str
    support_ids: tuple[str, ...]
    adjusted_p: float = 1.
    leader_stability: float | None = None
    effect_interval: tuple[float, float] | None = None
    fingerprint: bytes = b''
    ranked: bool = False
    small_sample_method: str | None = None

    @property
    def strength(self):
        return abs(self.effect)

    @property
    def symbol(self):
        if self.ranked:
            return {'pearson': 'rho', 'cramer': 'V', 'eta': 'eta(rank)'}[self.kind]
        return {'pearson': 'r', 'cramer': 'V', 'eta': 'eta'}[self.kind]


def _label(value):
    return normalize(value).replace('_', ' ') or str(value).strip()


def _excluded(column, target):
    name = normalize(column)
    return (column == target or name in {'id', 'index', 'unnamed_0', 'company', 'client', 'customer'}
            or name.startswith(('unnamed', 'column_id', 'column_entity', 'column_timestamp'))
            or name.endswith('_id'))


def _frames(sources):
    records = [record for source in sources for record in source.records]
    frame = pd.DataFrame([record.model_extra or {} for record in records])
    ids = dict(enumerate(record.id for record in records))
    columns = [col for col in frame if not _excluded(col, '')]
    if columns:
        frame = frame.loc[~frame[columns].duplicated()]
    return frame, ids


def _numeric(series):
    if not is_numeric(series):
        return None
    values = numeric_values(series)
    return values if values.notna().sum() >= MIN_ROWS and values.nunique() > 1 else None


def _categorical(series):
    text = series.astype('string').str.strip().replace('', pd.NA)
    counts = text.value_counts()
    if len(text.dropna()) < MIN_ROWS or not 2 <= len(counts) <= MAX_TARGET_CLASSES or counts.min() < MIN_GROUP:
        return None
    return text


def _continuous(series):
    """True when the column's magnitudes are measurements rather than codes.

    Ranks are a standard robustness step for measurements. Rank-transforming a
    count, a class code or a group index would advertise a linear coefficient
    the number does not have, so those keep the untransformed kernel.
    """
    if series is None:
        return False
    values = numeric_values(series) if is_numeric(series) else pd.to_numeric(series, errors='coerce')
    values = values.dropna().to_numpy(dtype=float)
    return bool(values.size and not np.allclose(values % 1, 0))


def _ranks(values):
    """Average ranks: bounded influence, so corrupt rows cannot mask an effect."""
    return pd.Series(np.asarray(values, dtype=float)).rank(method='average').to_numpy()


def _effect(x, y, kind, rank=False):
    """Array-only kernels keep testing independent of optional scipy/ML."""
    if rank:
        # For eta only x is numeric; y contains group IDs, never ranks.
        x = _ranks(x)
        if kind == 'pearson':
            y = _ranks(y)
    if kind == 'pearson':
        a, b = x - x.mean(), y - y.mean()
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        return min(1., max(-1., float(np.dot(a, b) / denom))) if denom > 0 else 0.
    if kind == 'eta':
        counts = np.bincount(y)
        centered = x - x.mean()
        sums = np.bincount(y, weights=centered, minlength=len(counts))
        total = float(np.sum(centered ** 2))
        between = float(np.sum(sums[counts > 0] ** 2 / counts[counts > 0]))
        return math.sqrt(min(1., max(0., between / total))) if total > 0 else 0.
    nx, ny = int(x.max()) + 1, int(y.max()) + 1
    observed = np.bincount(x * ny + y, minlength=nx * ny).reshape(nx, ny)
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / len(x)
    chi2 = np.divide((observed - expected) ** 2, expected, out=np.zeros_like(expected), where=expected > 0).sum()
    phi = max(0., chi2 / len(x) - (nx - 1) * (ny - 1) / (len(x) - 1))
    denom = min(nx - (nx - 1) ** 2 / (len(x) - 1) - 1, ny - (ny - 1) ** 2 / (len(x) - 1) - 1)
    return math.sqrt(min(1., phi / denom)) if denom > 0 else 0.


def _cramers_v(x, y):
    pair = pd.DataFrame({'x': x, 'y': y}).dropna()
    return _effect(pd.factorize(pair.x)[0], pd.factorize(pair.y)[0], 'cramer') if len(pair) >= MIN_ROWS else None


def _correlation_ratio(feature, target):
    pair = pd.DataFrame({'x': feature, 'y': target}).dropna()
    return _effect(pair.x.to_numpy(dtype=float), pd.factorize(pair.y)[0], 'eta') if len(pair) >= MIN_ROWS else None


def _partition_fingerprint(series):
    """Identify columns that encode the same grouping of the same rows.

    ``country``, ``country_code`` and ``country_iso2`` are the same evidence
    expressed three ways. Without this, the bootstrap tie-break sees three
    equally good candidates, reports zero leader stability and withholds the
    conclusion even though the grouping is measured, strong and reproducible.
    """
    # First-occurrence codes are invariant to arbitrary category names.
    # Include row identities so different missing-value masks stay distinct.
    codes = pd.factorize(series, sort=False)[0].astype(np.int64)
    rows = np.asarray(series.index, dtype=np.int64)
    return rows.tobytes() + b'|' + codes.tobytes()


def _trivial_numeric(series, target):
    """Row identifiers and monotone sequence numbers describe the row, not the outcome.

    A primary key correlates with anything ordered by row position and would
    otherwise win the ranking on a perfect coefficient.
    """
    values = series.dropna().to_numpy(dtype=float)
    if len(values) < MIN_ROWS:
        return False
    if np.unique(values).size != values.size:
        return False
    steps = np.diff(np.sort(values))
    return bool(steps.size and np.allclose(steps, steps[0]))


def _findings(frame, ids, target, kind_hint=None):
    order = np.argsort(pd.util.hash_pandas_object(frame, index=False).to_numpy(), kind='stable')
    frame = frame.iloc[order]
    kind = kind_hint or target_kind(frame[target], target)
    y = numeric_values(frame[target]) if kind == 'numeric' else frame[target].astype('string').str.strip().replace('', pd.NA)
    valid = y.notna()
    frame, y = frame.loc[valid], y.loc[valid]
    if y.nunique() < 2:
        return []
    sparse_small_groups = kind == 'categorical' and len(frame) < 60 and y.value_counts().min() < MIN_GROUP
    if len(frame) < MIN_ROWS or sparse_small_groups:
        from .small_samples import analyze
        associations = analyze(frame, ids, target, kind, MIN_EFFECT)
        associations = sorted((item for item in associations
                               if abs(item.effect) >= MIN_EFFECT and item.adjusted_p <= ALPHA),
                              key=lambda item: (-abs(item.effect), item.left))
        return [_Finding(item.left, target, item.effect, item.metric, item.rows, 'associated',
                         item.evidence_ids[:MAX_SUPPORT], adjusted_p=item.adjusted_p,
                         ranked=item.symbol != 'V', small_sample_method=item.method)
                for item in associations[:MAX_HYPOTHESES]]
    if kind == 'categorical':
        if y.nunique() > MAX_TARGET_CLASSES or y.value_counts().min() < MIN_GROUP:
            return []
        global_y = pd.factorize(y, sort=True)[0]
    else:
        global_y = y.to_numpy(dtype=float)
    rng = np.random.default_rng(20261129)
    permutations = np.array([rng.permutation(global_y) for _ in range(PERMUTATIONS)])
    max_null = np.zeros(PERMUTATIONS)
    found = []
    bootstrap_inputs = {}
    linked_fields = outcome_linked_fields(frame, target)
    for col in frame:
        if _excluded(col, target) or is_calendar_context(col) or col in linked_fields:
            continue
        numeric = _numeric(frame[col])
        categorical = None if numeric is not None else _categorical(frame[col])
        if numeric is not None and _trivial_numeric(numeric, target):
            continue
        if numeric is None and categorical is None:
            continue
        x_series = numeric if numeric is not None else categorical
        mask = x_series.notna().to_numpy()
        if mask.sum() < MIN_ROWS:
            continue
        pair_y = global_y[mask]
        if len(np.unique(pair_y)) < 2:
            continue
        if kind == 'categorical' and np.unique(pair_y, return_counts=True)[1].min() < MIN_GROUP:
            continue
        if categorical is not None:
            x = pd.factorize(categorical.loc[x_series.notna()], sort=True)[0]
            if kind == 'numeric':
                metric, a, b = 'eta', pair_y, x
            else:
                metric, a, b = 'cramer', x, pair_y
        elif kind == 'categorical' and len(np.unique(pair_y)) > 2:
            metric, a, b = 'eta', numeric.to_numpy()[mask], pair_y
        else:
            metric, a, b = 'pearson', numeric.to_numpy()[mask], pair_y
        # Use ranks for measured values, including a numeric feature paired
        # with class labels; never rank eta's categorical group IDs.
        if metric == 'eta':
            # Rank the measured quantity, never the category labels. This
            # limits isolated extreme values for both directions of eta.
            measured = numeric_values(frame[target]) if categorical is not None else numeric
            robust = _continuous(measured)
        else:
            # Binary outcomes are codes, but their continuous feature can
            # still contain outliers. Ranking the pair preserves its coding.
            robust = (numeric is not None and _continuous(numeric)
                      and (kind == 'categorical' or _continuous(numeric_values(frame[target]))))
        effect = _effect(a, b, metric, robust)
        if not math.isfinite(effect):
            continue
        for index, shuffled in enumerate(permutations[:, mask]):
            null = _effect(shuffled, x, metric, robust) if categorical is not None and kind == 'numeric' else _effect(a, shuffled, metric, robust)
            max_null[index] = max(max_null[index], abs(null))
        support = tuple(ids[int(index)] for index in frame.index[mask][:MAX_SUPPORT] if int(index) in ids)
        found.append(_Finding(col, target, effect, metric, int(mask.sum()), 'associated', support,
                              fingerprint=(_partition_fingerprint(x_series.loc[x_series.notna()]) if categorical is not None
                                           else b'numeric:' + col.encode('utf-8')),
                              ranked=bool(robust)))
        mapping = np.full(len(frame), -1, dtype=int)
        mapping[np.flatnonzero(mask)] = np.arange(int(mask.sum()))
        bootstrap_inputs[col] = (a, b, metric, mapping, robust)
    # One shared shuffle per iteration across all eligible columns controls
    # selecting the maximum effect among multiple comparisons.
    found = [replace(item, adjusted_p=float((1 + np.sum(max_null >= item.strength - 1e-12)) / (PERMUTATIONS + 1)))
             for item in found if item.strength >= MIN_EFFECT]
    found.sort(key=lambda item: (item.adjusted_p > ALPHA, -item.strength, item.feature))
    if found and found[0].adjusted_p <= ALPHA and found[0].strength >= CONFIRM_EFFECT:
        eligible = [item for item in found if item.adjusted_p <= ALPHA]
        eligible_feature_fingerprint = {item.feature: item.fingerprint for item in eligible}
        leader = found[0]
        wins, effects = 0, []
        for _ in range(100):
            draw = rng.integers(0, len(frame), size=len(frame))
            strengths = {}
            for item in eligible:
                a, b, metric, mapping, robust = bootstrap_inputs[item.feature]
                chosen = mapping[draw]
                chosen = chosen[chosen >= 0]
                value = abs(_effect(a[chosen], b[chosen], metric, robust)) if len(chosen) >= MIN_ROWS else 0.
                strengths[item.feature] = value
            effects.append(strengths[leader.feature])
            # Redundant encodings of one grouping are the same candidate, so a
            # rerun cannot promote a different column and there is no ambiguity
            # to punish. A genuinely different column on a par still counts.
            rivals = [value for feature, value in strengths.items()
                      if feature != leader.feature
                      and eligible_feature_fingerprint[feature] != eligible_feature_fingerprint[leader.feature]]
            wins += all(strengths[leader.feature] >= value - 1e-10 for value in rivals)
        found[0] = replace(leader, leader_stability=wins / 100,
                           effect_interval=tuple(float(v) for v in np.quantile(effects, [.025, .975])))
    # Show distinct candidates rather than spending every visible slot on
    # alternative encodings of the same categorical grouping.
    distinct, fingerprints = [], set()
    for item in found:
        if item.fingerprint in fingerprints:
            continue
        fingerprints.add(item.fingerprint)
        distinct.append(item)
    return distinct[:MAX_HYPOTHESES]


def _title(item):
    return f'{_label(item.feature)} is associated with {_label(item.target)}'


def _rationale(item):
    if item.small_sample_method:
        return (f'Preliminary small-sample association: {_label(item.feature)} and {_label(item.target)}: '
                f'{item.symbol}={item.effect:+.3f}, n={item.rows}; Holm-adjusted p={item.adjusted_p:.4f}; '
                f'{item.small_sample_method}. Full-sample exploration, without an independent confirmation set. '
                'The effect is not predictive accuracy or a causal explanation. '
                + ('Near-perfect relation: check redundant encodings or target leakage. ' if item.strength >= .995 else '')
                + 'More observations are needed.')
    return (f'{_label(item.feature)} and {_label(item.target)}: {item.symbol}={item.effect:+.3f}, '
            f'n={item.rows} usable unique rows; family-wise permutation p={item.adjusted_p:.3f} '
            f'({PERMUTATIONS} permutations across all tested columns). '
            'Score is absolute effect size, not predictive accuracy or a probability. '
            'Association is not proof of causation. '
            + ('Near-perfect association: check duplicate measurements and target leakage. ' if item.strength >= .995 else '')
            + (f'Within-sample bootstrap: leader in {item.leader_stability:.0%} of 100 resamples; '
               f'effect percentile interval {item.effect_interval[0]:.3f} to {item.effect_interval[1]:.3f}. '
               'This does not measure full-population representativeness. ' if item.leader_stability is not None else '')
            + ('Rank-based statistic: numeric values were replaced by average ranks to limit extreme-value influence. ' if item.ranked else '')
            + 'Cited IDs are examples, not the complete calculation input.')


def _profile_hypotheses(observations):
    grouped = {}
    for o in observations:
        if o.kind == 'anomaly' and o.metric:
            grouped.setdefault(o.metric, []).extend(o.evidence_ids)
    return [Hypothesis(id=f'H{i}', title=f'Unusual readings in {_label(metric)}', verdict='open',
                       rationale=f'{len(refs)} outlying readings; a data-quality finding, not a causal explanation.',
                       supporting_evidence_ids=list(dict.fromkeys(refs))[:MAX_SUPPORT],
                       missing_information=['A usable outcome column and independent validation'])
            for i, (metric, refs) in enumerate(sorted(grouped.items(), key=lambda item: -len(item[1]))[:MAX_HYPOTHESES], 1)]


def run(data: AnalysisData, sources: list[Source], observations, target_hint=None) -> DiagnosisResult:
    frame, ids = _frames(sources)
    observations = list(observations or ())
    total = sum(len(s.records) for s in sources)
    meta = ResultMeta(mode='live', llm='none', generated_at=pd.Timestamp.now(tz='UTC').to_pydatetime())
    uncertainty = [
        'Tabular association profiling only: no predictor was fitted and no held-out predictive accuracy was measured.',
        'The permutation test assumes exchangeable independent cases; time dependence, repeated entities and confounding need task-specific validation.',
        f'{total} sampled rows, {len(frame)} unique analytic rows; duplicates do not increase support.',
    ]
    for source in sources:
        details = dataset_metadata(source)
        uncertainty.append(f'Source coverage: {details.get("rows", str(len(source.records)))} rows; sampling={details.get("sampling", "unspecified")}.')
        if details.get('timestamp') == 'synthetic' or details.get('invalid_timestamps', '0') != '0':
            uncertainty.append('Synthetic or invalid timestamps are transport placeholders, not a factual timeline.')
    uncertainty.extend((o.statement or o.description) for o in observations if o.kind == 'data_quality' and (o.statement or o.description))
    target = detect_target(frame, target_hint) if not frame.empty else None
    kind_hint = next((dataset_metadata(s).get('target_kind') for s in sources
                      if dataset_metadata(s).get('target_kind') in {'numeric', 'categorical'}), None)
    kind = kind_hint or (target_kind(frame[target], target) if target else None)
    if target and normalize(target) == 'deposit' and any(normalize(col) == 'duration' for col in frame):
        uncertainty.append('Prediction timing: duration is the length of the completed call. It can describe past outcomes, but is unavailable before a call and must be excluded from a pre-call prediction model.')
    if target and kind == 'categorical':
        counts = frame[target].value_counts(dropna=False)
        uncertainty.append('Sample outcome counts: ' + ', '.join(f'{label}={count}' for label, count in counts.items()))
        for source in sources:
            details = dataset_metadata(source)
            population = details.get('population_classes', 'unknown')
            uncertainty.append(f'Full-file outcome classes: {population}; smallest full-file class: {details.get("population_min_class", "unknown")}.')
    unit_columns = [col for col in frame
                    if target and normalize(target) in {'value', 'amount'}
                    and normalize(col) in {'unit', 'units', 'measurement_unit', 'measure', 'measure_code'}
                    and frame[col].nunique(dropna=True) > 1]
    unit_note = None
    if unit_columns:
        units = ', '.join(str(value) for value in frame[unit_columns[0]].dropna().unique()[:6])
        unit_note = (f'Mixed measurement scales: {_label(target)} is pooled across {unit_columns[0]} ({units}). '
                     'Overall associations can reflect different units or measures. Compare records within the same measurement scale before interpreting a substantive driver.')
        uncertainty.append(unit_note)
    linked_fields = outcome_linked_fields(frame, target) if target else {}
    calendar_fields = [col for col in frame if col != target and is_calendar_context(col)]
    if calendar_fields:
        uncertainty.append('Calendar context: ' + ', '.join(calendar_fields) +
                           ' describe recording time and are excluded from explanatory hypotheses. '
                           'Temporal differences can reflect reporting or sample composition; they are not a causal explanation.')
    uncertainty.extend(linked_fields.values())
    outcome_summary = None
    if target and normalize(target) == 'is_fatal':
        flags = binary_values(frame[target]).dropna()
        fatal = int((flags == 1).sum())
        if len(flags):
            outcome_summary = (f'Outcome summary: {fatal} of {len(flags)} recorded incidents were fatal '
                               f'({100 * fatal / len(flags):.1f}% of these incident records); '
                               f'{len(flags) - fatal} were non-fatal. This is not fatality risk per flight.')
            uncertainty.append(outcome_summary)
    usable_target_rows = (int((numeric_values(frame[target]) if kind == 'numeric' else frame[target]).notna().sum())
                          if target else len(frame))
    sparse_small_groups = bool(target and kind == 'categorical' and usable_target_rows < 60
                               and frame[target].value_counts().size
                               and frame[target].value_counts().min() < MIN_GROUP)
    small_sample = usable_target_rows < MIN_ROWS or sparse_small_groups
    if len(frame) < 60 or small_sample:
        uncertainty.append(f'Small sample: {len(frame)} unique rows, {usable_target_rows} usable outcome rows. '
                           'Preliminary full-sample tests replace an unsupported split into discovery and confirmation rows. '
                           'At least 5 usable pairs and 2 records per category are needed. '
                           'Statistical findings remain exploratory; no independent predictive validation is available.')
    findings = _findings(frame, ids, target, kind) if target else []
    confirmed = bool(findings and findings[0].strength >= CONFIRM_EFFECT and findings[0].adjusted_p <= ALPHA
                     and findings[0].leader_stability is not None and findings[0].leader_stability >= .6)
    if findings:
        hypotheses = [Hypothesis(id=f'H{i}', title=_title(item), verdict='confirmed' if confirmed and i == 1 else 'open',
                                score=round(min(1., item.strength), 3), rationale=_rationale(item),
                                supporting_evidence_ids=list(item.support_ids),
                                missing_information=['Independent validation before predictive or causal claims'])
                      for i, item in enumerate(findings, 1)]
        top = findings[0]
        explanation = (f'Tabular association profile for {target} ({kind} outcome), using {len(frame)} unique sampled rows. '
                       f'The strongest candidate is {_label(top.feature)}: {top.symbol}={top.effect:+.3f}, '
                       f'n={top.rows}, adjusted permutation p={top.adjusted_p:.3f}. '
                       + ('Conclusion: this association clears the effect-size, family-wise randomization and leader-stability checks. ' if confirmed else
                          ('Conclusion: measured associations are present, but the leading candidate is not stable enough to select a unique winner. '
                           if top.strength >= CONFIRM_EFFECT and top.adjusted_p <= ALPHA else
                           'Conclusion: the measured candidates do not clear the required effect-size or randomization checks. '))
                       + 'This is not proof of causation or a validated prediction for new records. No calibrated confidence is available.')
    else:
        hypotheses = [] if linked_fields or small_sample else _profile_hypotheses(observations)
        if not target:
            reason = 'No outcome column was detected or supplied. Choose the outcome explicitly.'
        else:
            y = numeric_values(frame[target]) if kind == 'numeric' else frame[target].dropna()
            if y.dropna().nunique() < 2:
                reason = f'Outcome {_label(target)} is present but has fewer than two valid values/classes in this sample.'
            elif y.notna().sum() < 5:
                reason = f'Outcome {_label(target)} is present; fewer than 5 usable unique rows allow descriptive statistics only.'
            elif small_sample:
                reason = (f'Outcome {_label(target)} is present. Preliminary small-sample tests did not establish '
                          'a relationship after effect-size, category-coverage and multiple-testing checks.')
            elif kind == 'categorical' and (y.nunique() > MAX_TARGET_CLASSES or y.value_counts().min() < MIN_GROUP):
                reason = f'Outcome {_label(target)} is present, but categorical groups are too many or contain fewer than {MIN_GROUP} usable rows. Increase coverage or verify the outcome type.'
            else:
                reason = f'Outcome {_label(target)} is present; no supported candidate reaches the minimum measured effect {MIN_EFFECT:.2f} with enough usable pairs and group coverage.'
        explanation = f'{reason} Read {total} rows ({len(frame)} unique analytic rows). No cause or predictive accuracy is claimed.'
    if findings and findings[0].small_sample_method:
        top = findings[0]
        explanation = (f'Small-sample analysis for {_label(target)} using {usable_target_rows} usable unique rows. '
                       f'Preliminary finding: {_title(top)} ({top.symbol}={top.effect:+.3f}; '
                       f'Holm-adjusted p={top.adjusted_p:.4f}, {top.small_sample_method}). '
                       'This is a measured exploratory relationship, not an independently validated conclusion, '
                       'prediction accuracy or proof of causation.')
    if linked_fields and not findings:
        explanation = ((outcome_summary + ' ') if outcome_summary else '') + (
            'No independent explanatory attribute cleared the checks. Outcome-linked fields describe the label itself; '
            'calendar fields supply time context. These fields are not promoted to explanatory hypotheses. '
            + explanation)
    if unit_note:
        explanation += ' ' + unit_note
    return DiagnosisResult(incident_id=data.incident_id, status='completed' if confirmed else 'insufficient_data',
                           root_cause=hypotheses[0].title if confirmed else None,
                           root_cause_hypothesis_id='H1' if confirmed else None,
                           confidence=None, hypotheses=hypotheses, explanation=explanation,
                           evidence_chain=[EvidenceStep(step=i, statement=_rationale(item), evidence_ids=list(item.support_ids))
                                           for i, item in enumerate(findings, 1)],
                           uncertainty=list(dict.fromkeys(uncertainty)), meta=meta)
