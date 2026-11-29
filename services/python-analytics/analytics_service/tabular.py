"""Shared, conservative typing for tabular profiling (no imputation)."""
from __future__ import annotations

import re
from urllib.parse import quote, unquote
import numpy as np
import pandas as pd


def normalize(name: str) -> str:
    name = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', str(name).strip())
    return re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')


def numeric_values(series: pd.Series) -> pd.Series:
    """Accept ordinary numbers, currency and explicit mi/km suffixes.

    Commas must be digit-group separators (western thousands or Indian lakh /
    crore, where only the last group has three digits); ambiguous decimal-comma
    strings are left missing. Do not extract arbitrary digits from IDs or free
    text. Values remain in the column's original units (percent stays percent).
    """
    if pd.api.types.is_bool_dtype(series):
        return pd.Series(np.nan, index=series.index, dtype=float)
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors='coerce').astype(float).replace([np.inf, -np.inf], np.nan)
    text = series.astype('string').str.strip()
    text = text.str.replace(r'^\((.*)\)$', r'-\1', regex=True)
    text = text.str.replace(r'^([+-]?)\s*[$€£¥]\s*', r'\1', regex=True)
    text = text.str.replace(r'\s*(?:USD|EUR|GBP|mi\.?|miles?|km|%)$', '', regex=True, flags=re.I)
    valid = text.str.fullmatch(r'[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d+)?'
                               r'|\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', na=False)
    return pd.to_numeric(text.where(valid).str.replace(',', '', regex=False), errors='coerce').astype(float).replace([np.inf, -np.inf], np.nan)


def is_numeric(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series):
        return False
    present = series.notna() & series.astype('string').str.strip().ne('')
    return bool(present.any() and numeric_values(series)[present].notna().mean() >= .9)


CLASSIFICATION_NAMES = {
    'target', 'label', 'class', 'outcome', 'is_fraud', 'is_fraudulent', 'fraud',
    'deposit', 'loan_status', 'loan_approved', 'default', 'is_default', 'churn',
    'attrition', 'converted', 'purchased', 'survived', 'is_fatal', 'severity',
    'sentiment', 'exited', 'travel_insurance',
}
REGRESSION_NAMES = {'price', 'salary', 'cost', 'charges', 'sales', 'revenue', 'close', 'value', 'financial_distress'}


def target_kind(series: pd.Series, name: str) -> str:
    """Numeric measures stay numeric even on samples with 30/50 values."""
    if pd.api.types.is_bool_dtype(series):
        return 'categorical'
    if not is_numeric(series):
        return 'categorical'
    values = numeric_values(series).dropna()
    key = normalize(name)
    if key in REGRESSION_NAMES:
        return 'numeric'
    if values.nunique() <= 2:
        return 'categorical'
    # Recognized class labels can use integer codes. Arbitrary continuous
    # targets are never converted to categories just because n <= 50.
    if key in CLASSIFICATION_NAMES and values.nunique() <= 50 and (values % 1 == 0).all():
        return 'categorical'
    return 'numeric'


def encode_dataset_metadata(dataset_id: str, fields: dict[str, object]) -> str:
    # Preserve the historical readable format unless a value needs escaping.
    escaped = any(any(char in str(value) for char in ';=%') for value in fields.values())
    values = {key: quote(str(value), safe='') if escaped else str(value) for key, value in fields.items()}
    if escaped:
        values['encoding'] = 'url'
    return f"dataset:{quote(dataset_id, safe='')};" + ';'.join(f'{key}={value}' for key, value in values.items())


def dataset_metadata(source) -> dict[str, str]:
    fields = dict(part.split('=', 1) for part in (source.description or '').split(';')[1:] if '=' in part)
    if fields.get('encoding') == 'url':
        return {key: unquote(value) for key, value in fields.items() if key != 'encoding'}
    return fields


def has_real_time(source) -> bool:
    meta = dataset_metadata(source)
    return not (source.description or '').startswith('dataset:') or (
        meta.get('timestamp', 'synthetic') != 'synthetic' and meta.get('invalid_timestamps', '0') == '0')


def is_calendar_context(column: str) -> bool:
    """Calendar coordinates are context; model_year and experience stay features."""
    name = normalize(column)
    units = {'year', 'month', 'day', 'quarter', 'date', 'datetime', 'timestamp', 'period'}
    if name in units:
        return True
    return any(name == f'{prefix}_{unit}' for prefix in
               ('event', 'incident', 'record', 'report', 'calendar', 'observation', 'fiscal')
               for unit in units)


def binary_values(series: pd.Series) -> pd.Series:
    if is_numeric(series):
        values = numeric_values(series)
        return values.where(values.isin([0, 1]))
    return series.astype('string').str.strip().str.lower().map({
        'true': 1., 'yes': 1., '1': 1., 'false': 0., 'no': 0., '0': 0.})


def outcome_linked_fields(frame: pd.DataFrame, target: str) -> dict[str, str]:
    """Recognize definition-equivalent flag/count pairs, not arbitrary correlations."""
    name = normalize(target)
    if not name.startswith(('is_', 'has_')):
        return {}
    concept = name.split('_', 1)[1]
    names = {concept, concept + '_count', 'number_of_' + concept, 'num_' + concept}
    if concept == 'fatal':
        names.update({'fatalities', 'fatality_count', 'deaths', 'death_count', 'number_of_fatalities'})
    flag = binary_values(frame[target])
    linked = {}
    for column in frame:
        if column == target:
            continue
        if normalize(column) in names and is_numeric(frame[column]):
            counts = numeric_values(frame[column])
            mask = flag.notna() & counts.notna()
            valid_count = int(mask.sum())
            agrees = (counts[mask] > 0).astype(float) == flag[mask]
            if valid_count >= 30 and flag[mask].nunique() == 2 and (counts[mask] >= 0).all() and agrees.all():
                linked[column] = (f'Outcome-linked field: {target} equals ({column} > 0) in every comparable row. '
                                  'This describes the outcome itself and is excluded from explanatory candidates.')
            elif concept == 'fatal' and valid_count:
                mismatches = int((~agrees).sum())
                linked[column] = (f'Outcome-linked field: {column} counts fatalities in the recorded outcome, '
                                  'so it is excluded from explanatory candidates. '
                                  f'The count and flag disagree on {mismatches} comparable rows; verify the input encoding.')
        if (concept == 'fatal' and normalize(column) in {'severity', 'incident_severity', 'accident_severity'}
                and frame[column].astype('string').str.lower().str.contains('fatal', na=False).any()):
            linked[column] = (f'Outcome-linked field: {column} contains fatal-outcome labels. '
                              'It describes recorded severity and is excluded from explanatory candidates.')
    return linked
