"""Small-sample association tests without asymptotic or hold-out claims."""
from dataclasses import dataclass, replace
from itertools import combinations, permutations
from math import comb

import numpy as np
import pandas as pd
from analytics_service.tabular import (is_numeric, numeric_values, target_kind,
    is_calendar_context, outcome_linked_fields, normalize)

MIN_PAIRS = 5
MIN_GROUP = 2
RESAMPLES = 1999
EXACT_MAX_ROWS = 7
ALPHA = .05


@dataclass(frozen=True)
class Association:
    left: str
    right: str
    effect: float
    metric: str
    symbol: str
    rows: int
    pvalue: float
    adjusted_p: float
    method: str
    evidence_ids: tuple[str, ...]


def _holm(pvalues):
    result = np.ones(len(pvalues))
    running = 0.
    for rank, index in enumerate(np.argsort(pvalues, kind='stable')):
        running = max(running, min(1., (len(pvalues) - rank) * pvalues[index]))
        result[index] = running
    return result


def fisher_exact_2x2(table):
    """Two-sided fixed-margin Fisher p, summing tables with probability <= observed."""
    table = np.asarray(table, dtype=int)
    a = int(table[0, 0]); total = int(table.sum())
    row = int(table[0].sum()); column = int(table[:, 0].sum())
    if not total or min(row, column, total-row, total-column) == 0:
        return 1.
    denominator = comb(total, row)
    def probability(value):
        return comb(column, value) * comb(total-column, row-value) / denominator
    observed = probability(a)
    return min(1., sum(probability(value) for value in
                      range(max(0, row+column-total), min(row, column)+1)
                      if probability(value) <= observed * (1 + 1e-12)))


def _column(series, forced=None):
    if forced == 'numeric' or (forced is None and is_numeric(series)):
        values = numeric_values(series)
        distinct = values.dropna().unique()
        if len(distinct) < 2:
            return None
        coded = len(distinct) <= min(10, len(series)//2) and np.allclose(distinct % 1, 0)
        if forced == 'numeric' or not coded:
            return True, values.to_numpy(dtype=float)
    values = series.astype('string').str.strip().replace('', pd.NA)
    counts = values.value_counts()
    if not 2 <= len(counts) <= min(10, len(series)//MIN_GROUP) or counts.min() < MIN_GROUP:
        return None
    return False, values.to_numpy()


def _null_effects(a, b, metric, indices):
    shuffled = b[indices]
    if metric == 'pearson':
        centered = a - a.mean()
        norm = np.linalg.norm(centered) * np.linalg.norm(b - b.mean())
        return np.einsum('ij,j->i', shuffled-b.mean(), centered) / norm
    if metric == 'eta':
        centered = a - a.mean()
        counts = np.bincount(b)
        between = np.zeros(len(indices))
        for group, count in enumerate(counts):
            if count:
                sums = np.einsum('ij,j->i', shuffled == group, centered)
                between += sums*sums/count
        return np.sqrt(np.clip(between/np.dot(centered,centered),0,1))
    nx, ny = int(a.max())+1, int(b.max())+1
    codes = a[None,:]*ny+shuffled+np.arange(len(indices))[:,None]*nx*ny
    observed = np.bincount(codes.ravel(),minlength=len(indices)*nx*ny).reshape(-1,nx,ny)
    expected = np.outer(np.bincount(a),np.bincount(b))/len(a)
    chi = np.divide((observed-expected)**2,expected,out=np.zeros_like(observed,dtype=float),where=expected>0).sum(axis=(1,2))
    phi = np.maximum(0.,chi/len(a)-(nx-1)*(ny-1)/(len(a)-1))
    denom = min(nx-(nx-1)**2/(len(a)-1)-1,ny-(ny-1)**2/(len(a)-1)-1)
    return np.sqrt(np.clip(phi/denom,0,1)) if denom>0 else np.zeros(len(indices))


def analyze(frame, ids, target=None, kind_hint=None, effect_floor=.3):
    """Correct across all eligible pairs before selecting any display shortlist."""
    from .dataset_diagnosis import _excluded, _effect, _ranks, _partition_fingerprint
    if len(frame)<MIN_PAIRS or (target is not None and target not in frame):
        return []
    order=np.argsort(pd.util.hash_pandas_object(frame,index=False).to_numpy(),kind='stable')
    frame=frame.iloc[order]
    linked=outcome_linked_fields(frame,target) if target else {}
    columns={}; aliases=set()
    for name in sorted(frame.columns):
        if name!=target and (_excluded(name,'') or is_calendar_context(name) or name in linked
                or normalize(name) in {'row_number','row_index','record_number','serial_number'}):
            continue
        forced=(kind_hint or target_kind(frame[name],name)) if name==target else None
        column=_column(frame[name],forced)
        if column is None:
            continue
        if not column[0] and name!=target:
            signature=_partition_fingerprint(frame[name])
            if signature in aliases:
                continue
            aliases.add(signature)
        columns[name]=column
    pairs=([(name,target) for name in columns if name!=target] if target in columns
           else [] if target else combinations(columns,2))
    rng=np.random.default_rng(20261201); index_cache={}; found=[]
    for left,right in pairs:
        numeric_x,x=columns[left]; numeric_y,y=columns[right]
        mask=pd.notna(x)&pd.notna(y)
        x,y=x[mask],y[mask]
        if len(x)<MIN_PAIRS or len(np.unique(x))<2 or len(np.unique(y))<2:
            continue
        if numeric_x and numeric_y:
            a,b,metric,symbol=_ranks(x),_ranks(y),'pearson','rho'
        elif numeric_x or numeric_y:
            values,labels=(x,y) if numeric_x else (y,x)
            b=pd.factorize(labels,sort=True)[0]
            if np.bincount(b).min()<MIN_GROUP:
                continue
            a,metric,symbol=_ranks(values),'eta','eta(rank)'
        else:
            a,b=pd.factorize(x,sort=True)[0],pd.factorize(y,sort=True)[0]
            if min(np.bincount(a).min(),np.bincount(b).min())<MIN_GROUP:
                continue
            metric,symbol='cramer','V'
        effect=float(_effect(a,b,metric)); n=len(a)
        if metric=='cramer' and len(np.unique(a))==len(np.unique(b))==2:
            table=np.bincount(a*2+b,minlength=4).reshape(2,2)
            pvalue,method=fisher_exact_2x2(table),'two-sided Fisher exact test'
        else:
            if n not in index_cache:
                index_cache[n]=(np.array(list(permutations(range(n))),dtype=int) if n<=EXACT_MAX_ROWS
                                else rng.permuted(np.tile(np.arange(n),(RESAMPLES,1)),axis=1))
            indices=index_cache[n]
            method=(f'exact permutation test ({len(indices)} pairings)' if n<=EXACT_MAX_ROWS
                    else f'Monte Carlo permutation test ({RESAMPLES} shuffles)')
            if abs(effect)<effect_floor:
                pvalue=1.
            else:
                extreme=int((np.abs(_null_effects(a,b,metric,indices))>=abs(effect)-1e-12).sum())
                pvalue=extreme/len(indices) if n<=EXACT_MAX_ROWS else (1+extreme)/(len(indices)+1)
        support=tuple(ids[int(i)] for i in frame.index[mask] if int(i) in ids)
        found.append(Association(str(left),str(right),effect,metric,symbol,n,float(pvalue),1.,method,support))
    adjusted=_holm([item.pvalue for item in found])
    return [replace(item,adjusted_p=float(p)) for item,p in zip(found,adjusted)]
