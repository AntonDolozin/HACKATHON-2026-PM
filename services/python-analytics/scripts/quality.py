"""Exact-content duplicate reporting and conservative robust numeric flags."""
import json
import math
from collections import defaultdict
from statistics import median


def duplicate_ids(records):
    """IDs of repeated content within one source; IDs themselves are excluded."""
    seen, duplicates = set(), []
    for record in records:
        content = {key: value for key, value in record.items() if key != "id" and value is not None}
        signature = json.dumps(content, sort_keys=True, default=str, allow_nan=False)
        if signature in seen:
            duplicates.append(record["id"])
        seen.add(signature)
    return duplicates


def anomalies(records):
    """Flag >3.5 scaled MAD, or a deviation from an >=80% constant baseline.

    At least five non-duplicate readings are required. These flags describe the
    supplied sample only; records are neither removed nor imputed.
    """
    duplicates = set(duplicate_ids(records))
    columns = defaultdict(list)
    for record in records:
        if record["id"] in duplicates:
            continue
        for field, value in record.items():
            if field != "id" and isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                columns[field].append((record["id"], value))
    for field, readings in columns.items():
        if len(readings) < 5:
            continue
        values = [value for _, value in readings]
        center = median(values)
        mad = median(abs(value - center) for value in values)
        repeated = sum(value == center for value in values) / len(values)
        for record_id, value in readings:
            if (mad > 0 and abs(value - center) / mad > 3.5 * 1.4826) or (mad == 0 and repeated >= 0.8 and value != center):
                yield field, record_id, value, center
