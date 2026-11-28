"""Descriptive statistics over supplied records; no fixture values or inferred baseline."""
from datetime import datetime, timezone

from analytics_service.models import StatisticsResult
from .finance import facts
from .quality import duplicate_ids, anomalies


def run(data):
    info = facts(data)
    summaries, timeline, observations, issues, duplicates = [], [], [], [], []
    for source in data.sources:
        records = [r.model_dump(mode="python", by_alias=True, exclude_unset=True) for r in source.records]
        source_duplicates = duplicate_ids(records)
        duplicates.extend(source_duplicates)
        times = [r["timestamp"] for r in records]
        values = [value for record in records for value in record.values()]
        empty = sum(value is None or (isinstance(value, str) and not value.strip()) for value in values)
        summaries.append({"id": source.id, "recordCount": len(records),
                          "timeRange": {"from": min(times) if times else None, "to": max(times) if times else None},
                          "duplicateCount": len(source_duplicates), "missingRate": empty / len(values) if values else 0})
        if source_duplicates:
            issues.append({"sourceId": source.id, "severity": "medium",
                           "description": "Repeated content under distinct IDs: " + ", ".join(source_duplicates) + ". Records are retained; they are not independent corroboration."})
        for field, record_id, value, center in anomalies(records):
            observations.append({"id": f"O{len(observations) + 1}", "kind": "anomaly",
                                 "statement": f"{source.id}.{field}: {record_id} differs from the sample median under the documented robust outlier rule; this does not establish fraud or causation.",
                                 "metric": field, "value": value, "baseline": center, "evidenceIds": [record_id]})
        if len(records) < 3:
            issues.append({"sourceId": source.id, "severity": "medium", "description": "Fewer than three records; no population-level inference is possible."})
        observations.append({"id": f"O{len(observations) + 1}", "kind": "data_quality",
                             "statement": f"{source.name or source.id}: {len(records)} supplied records.",
                             "metric": "record_count", "value": len(records), "evidenceIds": [r["id"] for r in records]})
        for record in records:
            label = record.get("type") or record.get("topic") or record.get("template") or record.get("component") or "record"
            timeline.append({"timestamp": record["timestamp"], "sourceId": source.id,
                             "label": f"{label}: {record['id']}", "evidenceIds": [record["id"]]})
    for evidence in data.evidence:
        timeline.append({"timestamp": evidence.timestamp, "description": evidence.observation, "evidenceIds": [evidence.id]})
    duplicates.extend(duplicate_ids([item.model_dump(mode="python", by_alias=True) for item in data.evidence]))
    if info["closures"]:
        observations.append({"id": f"O{len(observations) + 1}", "kind": "temporal_order",
                             "statement": f"{len(info['closures'])} account closures are present in the supplied records; no historical baseline was supplied.",
                             "metric": "account_closure_count", "value": len(info["closures"]),
                             "evidenceIds": [r["id"] for _, r in info["closures"]]})
    if info["matches"]:
        count = len({m["entity"] for m in info["matches"]})
        observations.append({"id": f"O{len(observations) + 1}", "kind": "lag",
                             "statement": f"{count} distinct clients have a declined payment during gateway maintenance, a delivered notification, then closure within 24 hours.",
                             "metric": "matched_clients", "value": count,
                             "evidenceIds": sorted({ref for m in info["matches"] for ref in m["ids"]})})
    count = len(timeline)
    return StatisticsResult.model_validate({
        "incidentId": data.incident_id, "sources": summaries, "observations": observations,
        "timeline": sorted(timeline, key=lambda item: item["timestamp"]),
        "dataQuality": {"inputCount": count, "missingFields": [] if count else ["evidence or sources"], "duplicateIds": duplicates, "issues": issues},
        "meta": {"mode": "live", "llm": "none", "generatedAt": datetime.now(timezone.utc)},
    })
