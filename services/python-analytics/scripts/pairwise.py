"""Exploratory dataset pairs with independent confirmation, never causal claims.

Search every eligible within-source pair on a discovery split. Confirm only a
bounded, diverse shortlist on untouched rows, then apply Holm's correction to
all shortlisted tests (including failed/underpowered confirmation pairs).
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from analytics_service.models.results import Observation
from analytics_service.tabular import is_calendar_context, outcome_linked_fields, dataset_metadata
from .dataset_diagnosis import (_effect, _ranks, _numeric, _categorical,
                                _trivial_numeric, _excluded, _partition_fingerprint)

MIN_PAIRS = 30
MIN_EFFECT = .30
MAX_RESULTS = 20
MAX_PER_COLUMN = 3
PERMUTATIONS = 499
ALPHA = .05
SEED = 20261130


@dataclass
class _Column:
    name: str
    numeric: bool
    discovery: np.ndarray
    confirmation: np.ndarray


@dataclass
class _Pair:
    source: str
    left: _Column
    right: _Column
    effect: float
    rows: int
    confirmation_ids: np.ndarray


def _arrays(left, right, split):
    x, y = getattr(left, split), getattr(right, split)
    mask = pd.notna(x) & pd.notna(y)
    x, y = x[mask], y[mask]
    if len(x) < MIN_PAIRS or len(np.unique(x)) < 2 or len(np.unique(y)) < 2:
        return None
    if left.numeric and right.numeric:
        a, b, metric, symbol = _ranks(x), _ranks(y), 'pearson', 'rho'
    elif left.numeric or right.numeric:
        values, labels = (x, y) if left.numeric else (y, x)
        codes, levels = pd.factorize(labels, sort=True)
        if np.bincount(codes).min() < 5:
            return None
        a, b, metric, symbol = _ranks(values), codes, 'eta', 'eta(rank)'
    else:
        a, b = pd.factorize(x, sort=True)[0], pd.factorize(y, sort=True)[0]
        if min(np.bincount(a).min(), np.bincount(b).min()) < 5:
            return None
        metric, symbol = 'cramer', 'V'
    return a, b, metric, symbol, mask


def _columns(frame, discovery, confirmation, excluded=()):
    columns, aliases = [], set()
    for name in sorted(frame.columns):
        if _excluded(name, '') or is_calendar_context(name) or name in excluded:
            continue
        series = frame[name]
        numeric = _numeric(series.iloc[discovery])
        if numeric is not None:
            from analytics_service.tabular import numeric_values
            values = numeric_values(series)
            if _trivial_numeric(values, ''):
                continue
            # Small integer codes describe groups, not a linear distance
            # between arbitrary labels such as colour=1/2/3.
            distinct = numeric.dropna().unique()
            coded = len(distinct) <= 10 and np.allclose(distinct % 1, 0)
            if not coded:
                columns.append(_Column(str(name), True, values.iloc[discovery].to_numpy(),
                                       values.iloc[confirmation].to_numpy()))
                continue
        grouped = _categorical(series.iloc[discovery])
        if grouped is None:
            continue
        signature = _partition_fingerprint(grouped)
        if signature in aliases:
            continue
        aliases.add(signature)
        values = series.astype('string').str.strip().replace('', pd.NA)
        columns.append(_Column(str(name), False, values.iloc[discovery].to_numpy(),
                               values.iloc[confirmation].to_numpy()))
    return columns


def _holm(pvalues):
    adjusted = np.ones(len(pvalues))
    running = 0.
    for rank, index in enumerate(np.argsort(pvalues, kind='stable')):
        running = max(running, min(1., (len(pvalues) - rank) * pvalues[index]))
        adjusted[index] = running
    return adjusted


def dataset_correlations(sources):
    candidates = []
    small_sources = []
    for source in sources:
        frame = pd.DataFrame([record.model_extra or {} for record in source.records])
        columns = [c for c in frame if not _excluded(c, '')]
        if not columns:
            continue
        frame = frame.loc[~frame[columns].duplicated()]
        if len(frame) < MIN_PAIRS * 2:
            small_sources.append((source, frame))
            continue
        # Stable under record reordering. A fixed RNG assigns disjoint rows;
        # category names and the selected outcome never enter pair scoring.
        order = np.argsort(pd.util.hash_pandas_object(frame, index=False).to_numpy(), kind='stable')
        order = np.random.default_rng(SEED).permutation(order)
        midpoint = len(order) // 2
        discovery, confirmation = order[:midpoint], order[midpoint:]
        target = dataset_metadata(source).get('target')
        linked = outcome_linked_fields(frame, target) if target in frame else {}
        prepared = _columns(frame, discovery, confirmation, linked)
        ids = np.array([source.records[int(i)].id for i in frame.index])[confirmation]
        for left, right in combinations(prepared, 2):
            arrays = _arrays(left, right, 'discovery')
            if arrays is None:
                continue
            a, b, metric, symbol, mask = arrays
            effect = float(_effect(a, b, metric))
            if np.isfinite(effect) and abs(effect) >= MIN_EFFECT:
                candidates.append(_Pair(source.id, left, right, effect, len(a), ids))
    # A hub or repeated proxies must not hide relationships elsewhere.
    candidates.sort(key=lambda p: (-abs(p.effect), p.source, p.left.name, p.right.name))
    selected, degrees, selected_keys = [], Counter(), set()
    # First cover disjoint pairs, then fill remaining capacity. A tight cluster
    # of proxies for one feature must not consume every displayed slot.
    for cap in (1, MAX_PER_COLUMN):
        for pair in candidates:
            identity = (pair.source, pair.left.name, pair.right.name)
            keys = [(pair.source, pair.left.name), (pair.source, pair.right.name)]
            if identity in selected_keys or any(degrees[key] >= cap for key in keys):
                continue
            selected.append(pair)
            selected_keys.add(identity)
            degrees.update(keys)
            if len(selected) == MAX_RESULTS:
                break
        if len(selected) == MAX_RESULTS:
            break
    rng = np.random.default_rng(SEED + 1)
    pvalues, confirmed = [], []
    for pair in selected:
        arrays = _arrays(pair.left, pair.right, 'confirmation')
        if arrays is None:
            pvalues.append(1.)
            confirmed.append(None)
            continue
        a, b, metric, symbol, mask = arrays
        effect = float(_effect(a, b, metric))
        if abs(effect) < MIN_EFFECT or (metric == 'pearson' and np.sign(effect) != np.sign(pair.effect)):
            pvalues.append(1.)
            confirmed.append(None)
            continue
        extreme = sum(abs(_effect(a, rng.permutation(b), metric)) >= abs(effect) - 1e-12
                      for _ in range(PERMUTATIONS))
        pvalues.append((1 + extreme) / (PERMUTATIONS + 1))
        confirmed.append((effect, symbol, len(a), mask))
    observations = []
    for pair, measured, adjusted_p in zip(selected, confirmed, _holm(pvalues)):
        if measured is None or adjusted_p > ALPHA:
            continue
        effect, symbol, count, mask = measured
        observations.append(Observation(
            id=f'P{len(observations) + 1}', metric=f'{pair.left.name}~{pair.right.name}',
            description=(f'Replicated association: {pair.left.name} and {pair.right.name} '
                         f'({symbol}={effect:+.3f}; {pair.rows} discovery rows, {count} held-out confirmation rows; '
                         f'Holm-adjusted permutation p={adjusted_p:.3f} across {len(selected)} shortlisted pairs). '
                         'This is an observed association, not evidence that either value causes or changes the other. '
                         'Numeric ranks limit extreme-value influence; record references identify confirmation rows. '
                         'The tests assume independent rows; repeated entities or time dependence require further validation.'),
            value=round(effect, 3), strength=round(abs(effect), 3),
            evidence_ids=pair.confirmation_ids[mask].tolist()))
    if small_sources:
        from .small_samples import analyze, _holm as small_holm
        exploratory = []
        for source, frame in small_sources:
            target = dataset_metadata(source).get('target')
            linked = outcome_linked_fields(frame, target) if target in frame else {}
            filtered = frame.drop(columns=list(linked))
            ids = {int(i): source.records[int(i)].id for i in frame.index}
            exploratory.extend(analyze(filtered, ids, effect_floor=MIN_EFFECT))
        # Correct globally across all small-source pairs, not just displayed pairs.
        adjusted = small_holm([item.pvalue for item in exploratory])
        measured = [(item, p) for item,p in zip(exploratory,adjusted)
                    if abs(item.effect) >= MIN_EFFECT and p <= ALPHA]
        measured.sort(key=lambda pair: (-abs(pair[0].effect), pair[0].left, pair[0].right))
        degrees = Counter()
        for item,p in measured:
            if max(degrees[item.left],degrees[item.right]) >= MAX_PER_COLUMN:
                continue
            index = sum(o.id.startswith('E') for o in observations) + 1
            if index > MAX_RESULTS:
                break
            degrees.update([item.left,item.right])
            observations.append(Observation(id=f'E{index}', metric=f'{item.left}~{item.right}',
                description=(f'Exploratory small-sample association: {item.left} and {item.right} '
                             f'({item.symbol}={item.effect:+.3f}; n={item.rows} unique usable rows; '
                             f'Holm-adjusted p={p:.4f} across {len(exploratory)} tested pairs; {item.method}). '
                             'The full sample was used; there is no independent confirmation set. '
                             'This does not establish causation or predictive accuracy.'),
                value=round(item.effect,3),strength=round(abs(item.effect),3),
                evidence_ids=list(item.evidence_ids)))
    return observations
