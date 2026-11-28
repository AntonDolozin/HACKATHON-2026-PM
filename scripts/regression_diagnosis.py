#!/usr/bin/env python3
"""End-to-end regression check for the Dr. House diagnosis workflow.

The script talks to a running Java/Python/Redis stack over HTTP. It creates
throw-away incidents in Redis and leaves them there; it does not delete data.

Usage:
    ANALYTICS_MODE=live docker compose up -d --build
    python3 scripts/regression_diagnosis.py

What it checks:
  1. services are ready and Python runs in live mode;
  2. the canonical VIP churn sample creates a stored incident;
  3. live statistics contain the expected observations and timeline;
  4. live diagnosis finds the gateway root cause and rejects the obvious
     competitor-rate hypothesis with counter-evidence;
  5. every evidence ID referenced by the diagnosis exists in the input;
  6. results are stored under the incident's current revision;
  7. an incomplete incident returns insufficient_data;
  8. adding evidence increments the revision and invalidates old results.

Exit code 0 means all checks passed; 1 means at least one failed.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def call(base_url: str, timeout: float, method: str, path: str, body=None):
    """Perform one JSON request and return (status, decoded_body)."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw or "null")
        except json.JSONDecodeError:
            payload = raw
        return exc.code, payload


def as_dict(value):
    """Return value when it is a dict; otherwise an empty dict."""
    return value if isinstance(value, dict) else {}


def find_hypothesis(hypotheses, needle: str):
    """Return the first hypothesis whose title contains needle (case-insensitive)."""
    if not isinstance(hypotheses, list):
        return {}
    needle = needle.lower()
    return next(
        (item for item in hypotheses if needle in (item.get("title") or "").lower()),
        {},
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:18080",
                        help="Java application URL (default: %(default)s)")
    parser.add_argument("--timeout", type=float, default=60.0,
                        help="HTTP timeout in seconds (default: %(default)s)")
    args = parser.parse_args()

    failures: list[str] = []
    checks = 0

    def check(name: str, condition: bool, detail="") -> None:
        nonlocal checks
        checks += 1
        suffix = f" | {detail!r}" if detail != "" else ""
        print(("PASS" if condition else "FAIL") + f" | {name}{suffix}")
        if not condition:
            failures.append(name)

    def get(path: str):
        return call(args.base_url, args.timeout, "GET", path)

    def post(path: str, body):
        return call(args.base_url, args.timeout, "POST", path, body)

    # 1. The stack must be up and computing, not serving canned fixtures.
    status, ready = get("/api/health/ready")
    ready = as_dict(ready)
    check("readiness HTTP 200", status == 200, status)
    check("readiness status UP", ready.get("status") == "UP", ready)
    components = as_dict(ready.get("components"))
    mode = as_dict(components.get("python")).get("mode")
    check("python mode is live", mode == "live", mode)
    if failures:
        print("\nStart the stack with ANALYTICS_MODE=live before running this check.")
        print("RESULT:", f"{len(failures)} FAILED: {failures}")
        return 1

    # 2. Create a real incident from the canonical sample.
    status, envelope = get("/api/samples/vip-churn")
    sample = as_dict(as_dict(envelope).get("data"))
    check("sample endpoint HTTP 200", status == 200, status)
    check("sample contains sources", bool(sample.get("sources")), len(sample.get("sources") or []))
    if not sample.get("sources"):
        print("RESULT:", f"{len(failures)} FAILED: {failures}")
        return 1

    body = {key: sample[key] for key in
            ("title", "symptoms", "initialHypothesis", "sources") if sample.get(key) is not None}
    status, incident = post("/api/incidents", body)
    incident = as_dict(incident)
    check("incident created", status == 201, status)
    check("incident has an id", bool(incident.get("id")), incident.get("id"))
    if not incident.get("id"):
        print("RESULT:", f"{len(failures)} FAILED: {failures}")
        return 1
    incident_id = incident["id"]

    # 3. Statistics must be computed from the supplied records.
    status, stats = post("/api/statistics", {"data": {"incidentId": incident_id}})
    stats = as_dict(stats)
    meta = as_dict(stats.get("meta"))
    check("statistics HTTP 200", status == 200, status)
    check("statistics meta.mode is live", meta.get("mode") == "live", meta)
    check("statistics has five sources", len(stats.get("sources") or []) == 5,
          len(stats.get("sources") or []))
    metrics = {item.get("metric"): item for item in stats.get("observations") or []}
    for metric, expected in (("matched_clients", 3), ("account_closure_count", 4), ("amount", 26.625)):
        observation = metrics.get(metric, {})
        check(f"statistics {metric} is computed and cited",
              observation.get("value") == expected and bool(observation.get("evidenceIds")),
              observation.get("value"))
    check("statistics timeline has 15 entries", len(stats.get("timeline") or []) == 15,
          len(stats.get("timeline") or []))

    # 4. Diagnosis must find the hidden cause and challenge the obvious one.
    status, diag = post("/api/predictions", {"data": {"incidentId": incident_id}})
    diag = as_dict(diag)
    check("diagnosis HTTP 200", status == 200, status)
    check("diagnosis status completed", diag.get("status") == "completed", diag.get("status"))
    check("root cause is gateway disruption",
          "gateway disruption" in (diag.get("rootCause") or "").lower(),
          diag.get("rootCause"))

    hypotheses = diag.get("hypotheses") or []
    competitor = find_hypothesis(hypotheses, "competitor raised")
    gateway = find_hypothesis(hypotheses, "gateway disruption")
    check("competitor-rate hypothesis exists", bool(competitor), competitor.get("title"))
    check("competitor-rate hypothesis is marked obvious", competitor.get("obvious") is True,
          competitor.get("obvious"))
    check("competitor-rate hypothesis has counter-evidence",
          bool(competitor.get("contradictingEvidenceIds")),
          competitor.get("contradictingEvidenceIds"))
    check("counter-evidence includes the late rate change CR-001",
          "CR-001" in (competitor.get("contradictingEvidenceIds") or []),
          competitor.get("contradictingEvidenceIds"))
    check("gateway hypothesis exists", bool(gateway), gateway.get("title"))
    check("gateway hypothesis has at least two supporting records",
          len(gateway.get("supportingEvidenceIds") or []) >= 2,
          len(gateway.get("supportingEvidenceIds") or []))

    chain = diag.get("evidenceChain") or []
    if not isinstance(chain, list):
        chain = []
    check("evidence chain has three client steps", len(chain) == 3, len(chain))

    # 5. Every referenced evidence ID must exist in the supplied input.
    known_ids = {record.get("id") for source in sample["sources"]
                 for record in source.get("records", []) if record.get("id")}
    known_ids |= {item.get("id") for item in sample.get("evidence") or [] if item.get("id")}
    referenced = set()
    for hypothesis in (competitor, gateway):
        referenced |= set(hypothesis.get("supportingEvidenceIds") or [])
        referenced |= set(hypothesis.get("contradictingEvidenceIds") or [])
    for step in chain:
        referenced |= set(step.get("evidenceIds") or [])
    check("all diagnosis evidence IDs exist in the input", referenced <= known_ids,
          sorted(referenced - known_ids))

    # 6. Results must be stored for the current revision.
    status, snapshot = get(f"/api/incidents/{incident_id}/analysis")
    snapshot = as_dict(snapshot)
    check("stored analysis HTTP 200", status == 200, status)
    check("stored statistics present", snapshot.get("statistics") is not None)
    check("stored diagnosis present", snapshot.get("diagnosis") is not None)
    check("stored revision matches the incident",
          snapshot.get("revision") == incident.get("revision"), snapshot.get("revision"))

    # 7. Incomplete input must not produce a confident root cause.
    closure = {
        "id": "C1",
        "timestamp": "2026-11-20T10:00:00Z",
        "type": "account_closed",
        "entityId": "E1",
    }
    status, incomplete = post("/api/incidents", {
        "title": "Regression: one unexplained closure",
        "symptoms": ["A client left"],
        "sources": [{"id": "transactions", "name": "Transactions", "records": [closure]}],
    })
    incomplete = as_dict(incomplete)
    check("incomplete incident created", status == 201, status)
    if incomplete.get("id"):
        status, incomplete_diag = post("/api/predictions",
                                       {"data": {"incidentId": incomplete["id"]}})
        incomplete_diag = as_dict(incomplete_diag)
        check("incomplete diagnosis HTTP 200", status == 200, status)
        check("incomplete input returns insufficient_data",
              incomplete_diag.get("status") == "insufficient_data",
              incomplete_diag.get("status"))
        check("incomplete input has no root cause",
              incomplete_diag.get("rootCause") is None,
              incomplete_diag.get("rootCause"))
        check("incomplete input still explains the limitation",
              bool(incomplete_diag.get("explanation")),
              (incomplete_diag.get("explanation") or "")[:80])

    # 8. New evidence must invalidate results from the previous revision.
    before = incident.get("revision")
    status, updated = post(f"/api/incidents/{incident_id}/evidence", {
        "id": "EV-REGRESSION",
        "source": "manual",
        "timestamp": "2026-11-20T10:00:00Z",
        "observation": "Regression check: evidence added after analysis",
    })
    updated = as_dict(updated)
    check("evidence append HTTP 200", status == 200, status)
    check("revision incremented",
          isinstance(before, int) and updated.get("revision") == before + 1,
          f"{before} -> {updated.get('revision')}")
    status, old_snapshot = get(f"/api/incidents/{incident_id}/analysis")
    old_snapshot = as_dict(old_snapshot)
    check("old statistics invalidated", old_snapshot.get("statistics") is None)
    check("old diagnosis invalidated", old_snapshot.get("diagnosis") is None)
    check("snapshot uses the new revision",
          old_snapshot.get("revision") == updated.get("revision"),
          old_snapshot.get("revision"))

    print()
    if failures:
        print(f"RESULT: {len(failures)} FAILED out of {checks} checks: {failures}")
    else:
        print(f"RESULT: ALL {checks} CHECKS PASSED")
    print("Created incidents:", incident_id,
          (incomplete or {}).get("id") if (incomplete or {}).get("id") else "(none)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
