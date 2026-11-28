"""Transparent finance event matching. No fixture lookup, model or causal probability."""
from datetime import datetime, timedelta, timezone

from analytics_service.models import AnalysisData, DiagnosisResult
from analytics_service.models.results import EvidenceStep, Hypothesis, ResultMeta


def rows(data):
    return [(source.id, record.model_dump(mode="python", by_alias=True, exclude_none=True))
            for source in data.sources for record in source.records]


def aware(value):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return value if isinstance(value, datetime) and value.tzinfo is not None else None


def facts(data):
    records = rows(data)
    closures = [(s, r) for s, r in records if r.get("type") == "account_closed"]
    declines = [(s, r) for s, r in records if r.get("type") == "card_payment" and r.get("status") == "declined"]
    pushes = [(s, r) for s, r in records if r.get("template") == "payment_declined" and r.get("delivered") is True]
    maintenance = [(s, r) for s, r in records if r.get("component") == "payment-gateway" and aware(r.get("endTimestamp"))]
    rates = [(s, r) for s, r in records if isinstance(r.get("ratePct"), (int, float))
             and not isinstance(r.get("ratePct"), bool)
             and isinstance(r.get("previousRatePct"), (int, float))
             and r["ratePct"] > r["previousRatePct"]]
    matches = []
    rate_matches = []
    for cs, closure in closures:
        entity = closure.get("entityId")
        if not entity:
            continue
        found = False
        for ds, decline in declines:
            if decline.get("entityId") != entity:
                continue
            gap = closure["timestamp"] - decline["timestamp"]
            if not timedelta(0) <= gap <= timedelta(hours=24):
                continue
            for ps, push in pushes:
                if push.get("entityId") != entity or not decline["timestamp"] <= push["timestamp"] < closure["timestamp"]:
                    continue
                for ms, window in maintenance:
                    if not window["timestamp"] <= decline["timestamp"] <= aware(window["endTimestamp"]):
                        continue
                    matches.append({"entity": entity, "closure": closure["id"], "lag": gap.total_seconds() / 3600,
                                    "ids": [window["id"], decline["id"], push["id"], closure["id"]],
                                    "sources": {cs, ds, ps, ms}})
                    found = True
                    break
                if found:
                    break
            if found:
                break
        for rs, rate in rates:
            if rate["timestamp"] >= closure["timestamp"]:
                continue
            for ts, ticket in records:
                if (ticket.get("entityId") == entity and ticket.get("topic") == "better_rate_elsewhere"
                        and rate["timestamp"] <= ticket["timestamp"] <= closure["timestamp"]):
                    rate_matches.append({"entity": entity, "ids": [rate["id"], ticket["id"], closure["id"]],
                                         "sources": {cs, rs, ts}})
                    break
            if rate_matches and rate_matches[-1]["entity"] == entity:
                break
    return {"records": records, "closures": closures, "declines": declines, "rates": rates,
            "matches": matches, "rate_matches": rate_matches}


def run(data: AnalysisData) -> DiagnosisResult:
    info = facts(data)
    closures = info["closures"]
    matches = info["matches"]
    rate_matches = info["rate_matches"]
    linked_clients = {m["entity"] for m in matches}
    rate_clients = {m["entity"] for m in rate_matches}
    initial = data.initial_hypothesis.title if data.initial_hypothesis else "A competitor raised savings rates"
    initial_is_rates = any(word in initial.lower() for word in ("competitor", "rate", "interest", "konkur", "úrok"))
    initial_is_disruption = any(word in initial.lower() for word in ("gateway", "maintenance", "declin", "notification", "disruption"))
    disruption_title = initial if initial_is_disruption else "Gateway disruption and declined-payment notifications preceded account closures"
    rate_title = initial if initial_is_rates else "A competitor raised savings rates"
    support = sorted({ref for m in matches for ref in m["ids"]})
    rate_support = sorted({ref for m in rate_matches for ref in m["ids"]})
    unmatched = [r["id"] for _, r in closures if r.get("entityId") not in linked_clients]
    late_rates = [r["id"] for _, r in info["rates"] if closures and all(r["timestamp"] > c["timestamp"] for _, c in closures)]
    disruption = Hypothesis(
        id="H1" if initial_is_disruption else "H2", title=disruption_title, obvious=initial_is_disruption,
        supporting_evidence_ids=support,
        rationale=f"{len(linked_clients)} distinct clients have maintenance -> declined payment -> delivered notification -> closure within 24 hours.",
        missing_information=["Matched non-closing clients and a longer observation window", "Direct reasons for each account closure"],
    )
    rates = Hypothesis(
        id="H1" if not initial_is_disruption else "H2", title=rate_title, obvious=initial_is_rates,
        supporting_evidence_ids=rate_support, contradicting_evidence_ids=late_rates,
        rationale=f"{len(rate_clients)} distinct clients have a prior rate increase, a matching CRM reason and a later closure. {len(late_rates)} rate changes occur after every observed closure.",
        missing_information=["Earlier competitor rate history and reasons from other closing clients"],
    )
    hypotheses = [rates, disruption] if not initial_is_disruption else [disruption, rates]
    if data.initial_hypothesis and not initial_is_rates and not initial_is_disruption:
        rates.id, disruption.id = "H2", "H3"
        hypotheses.insert(0, Hypothesis(id="H1", title=initial, obvious=True,
                                       missing_information=["No rule connects the supplied records to this initial hypothesis"]))
    independent = len(set().union(*(m["sources"] for m in matches))) if matches else 0
    rate_independent = len(set().union(*(m["sources"] for m in rate_matches))) if rate_matches else 0
    disruption_ok = len(linked_clients) >= 2 and independent >= 2
    rates_ok = len(rate_clients) >= 2 and rate_independent >= 2
    winner = disruption if disruption_ok and not rates_ok else rates if rates_ok and not disruption_ok else None
    chain = [EvidenceStep(step=i + 1, statement=f"Client {m['entity']}: a declined payment during maintenance and a delivered notification preceded closure by {m['lag']:.2f} hours.",
                          evidence_ids=m["ids"]) for i, m in enumerate(matches)]
    for match in rate_matches:
        chain.append(EvidenceStep(step=len(chain) + 1,
                                  statement=f"Client {match['entity']}: a rate increase preceded a CRM reason citing better rates and a later account closure.",
                                  evidence_ids=match["ids"]))
    uncertainty = ["This is a deterministic event-matching rule, not proof of causation or a calibrated probability.",
                   "The sample does not establish the population baseline or non-closing control group."]
    if unmatched:
        uncertainty.append("Closures without the full maintenance/notification chain: " + ", ".join(unmatched))
    explanation = ("The best-supported candidate in the supplied records is: " + winner.title + ". " if winner else
                   "The supplied records do not distinguish a single sufficiently supported candidate. ")
    explanation += f"Matched disruption chains: {len(linked_clients)} clients; matched competitor-rate chains: {len(rate_clients)} clients. Temporal order alone does not prove the reason for leaving."
    return DiagnosisResult(incident_id=data.incident_id, status="completed" if winner else "insufficient_data",
                           root_cause=winner.title if winner else None,
                           hypotheses=hypotheses, evidence_chain=chain, explanation=explanation,
                           uncertainty=uncertainty,
                           meta=ResultMeta(mode="live", llm="none", generated_at=datetime.now(timezone.utc)))
