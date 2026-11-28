#!/usr/bin/env python3
"""Evaluate frozen synthetic scenarios; expected answers never enter the analyzer."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services/python-analytics"))
from analytics_service.models import AnalysisRequest
from analytics_service.service import ScriptService, Operation
from analytics_service.settings import Settings


def family(title):
    if not title: return "insufficient_data"
    text = title.lower()
    if "gateway" in text: return "gateway"
    if "competitor" in text or "savings rate" in text: return "rates"
    if "resource" in text or "cpu" in text: return "resource"
    if "configuration" in text or "retry" in text: return "configuration"
    return "other"


def ratio(numerator, denominator): return numerator / denominator if denominator else 0.0


def metrics(rows):
    truth = [row["expectedLabel"] for row in rows]
    predicted = [row["predictedLabel"] for row in rows]
    labels = sorted(set(truth) | set(predicted))
    f1 = {}
    for label in labels:
        tp = sum(a == b == label for a, b in zip(truth, predicted))
        fp = sum(b == label and a != label for a, b in zip(truth, predicted))
        fn = sum(a == label and b != label for a, b in zip(truth, predicted))
        f1[label] = ratio(2 * tp, 2 * tp + fp + fn)
    insufficient_tp = sum(a == b == "insufficient_data" for a, b in zip(truth, predicted))
    positive = [row for row in rows if row["expectedLabel"] != "insufficient_data"]
    false_initial = [row for row in rows if not row["initialIsCorrect"] and row["hasInitial"]]
    return {"cases": len(rows),
            "exactRootCauseAccuracy": ratio(sum(row["exactRootCorrect"] for row in rows), len(rows)),
            "top1HypothesisAccuracy": ratio(sum(row["top1Correct"] for row in positive), len(positive)),
            "top1Support": len(positive),
            "initialHypothesisFalsePositiveRate": ratio(sum(row["selectedInitial"] for row in false_initial), len(false_initial)),
            "falseInitialSupport": len(false_initial),
            "insufficientPrecision": ratio(insufficient_tp, predicted.count("insufficient_data")),
            "insufficientRecall": ratio(insufficient_tp, truth.count("insufficient_data")),
            "macroF1": ratio(sum(f1.values()), len(f1)), "perClassF1": f1}


def evaluate(root=ROOT, base_url=None):
    service = ScriptService(Settings(_env_file=None, mode="live", ml_enabled=False, llm_provider="stub"))
    all_rows = {"all-sources": [], "symptoms-only": []}
    digest = hashlib.sha256()
    cases = sorted((root / "data/benchmark/cases").glob("*.json"))
    expected_files = sorted((root / "data/benchmark/expected").glob("*.json"))
    if not cases or {p.name for p in cases} != {p.name for p in expected_files}:
        raise ValueError("Every benchmark case must have exactly one separate expected answer")
    for path in cases:
        raw = path.read_bytes(); digest.update(path.name.encode()); digest.update(raw)
        payload = json.loads(raw)
        for variant in all_rows:
            request = copy.deepcopy(payload)
            if variant == "symptoms-only":
                request["data"].update(evidence=[], sources=[])
            # Predict first: only the shared input model is handed to the analyzer.
            if base_url:
                req = urllib.request.Request(base_url.rstrip("/") + "/api/predictions",
                        data=json.dumps(request).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=75) as response: result = json.load(response)
                if (result.get("meta") or {}).get("mode") != "live": raise ValueError("Benchmark requires live mode")
            else:
                result = service.run(Operation.PREDICTION, AnalysisRequest.model_validate(request).data).model_dump(mode="json", by_alias=True)
            answer = json.loads((root / "data/benchmark/expected" / path.name).read_text(encoding="utf-8"))
            root_cause = result.get("rootCause")
            winner = next((h for h in result.get("hypotheses", []) if h["id"] == result.get("rootCauseHypothesisId")), None)
            winner = winner or next((h for h in result.get("hypotheses", []) if h["title"] == root_cause), None)
            # No selected winner is an abstention, not a top-1 success on a positive case.
            initial = request["data"].get("initialHypothesis", {}).get("title")
            all_rows[variant].append({"case": path.stem, "scenario": answer["scenario"],
                    "expectedLabel": answer["label"], "predictedLabel": family(root_cause),
                    "expectedRootCause": answer["rootCause"], "rootCause": root_cause,
                    "exactRootCorrect": root_cause == answer["rootCause"],
                    "top1Correct": bool(winner) and family(winner["title"]) == answer["label"],
                    "initialIsCorrect": answer["initialIsCorrect"], "hasInitial": bool(initial),
                    "selectedInitial": bool(root_cause and initial and root_cause == initial),
                    "status": result["status"]})
        digest.update((root / "data/benchmark/expected" / path.name).read_bytes())
    return {"benchmark": "synthetic scenario benchmark; not independent held-out or public-data accuracy",
            "mode": "live deterministic rules; optional ML and LLM disabled",
            "caseSetSha256": digest.hexdigest(), "metrics": {key: metrics(rows) for key, rows in all_rows.items()},
            "results": all_rows}


def markdown(report):
    lines = ["# Synthetic diagnosis benchmark", "", report["benchmark"], "", report["mode"], "",
        "| Input | N | Exact root cause (includes abstention) | Top-1 on positive cases | Initial false-positive rate | Insufficient precision | Insufficient recall | Macro F1 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, m in report["metrics"].items():
        values = [m[key] for key in ["exactRootCauseAccuracy", "top1HypothesisAccuracy", "initialHypothesisFalsePositiveRate", "insufficientPrecision", "insufficientRecall", "macroF1"]]
        lines.append(f"| {name} | {m['cases']} | " + " | ".join(f"{value:.1%}" for value in values) + " |")
    lines += ["", "Top-1 uses the selected hypothesis, not array order. It is measured only on cases with a known non-null cause. The initial false-positive denominator contains cases with an initial hypothesis that is not the expected winner. Macro F1 includes abstention as a class.", "", "## Per-case results (all sources)", "", "| Case | Scenario | Expected | Predicted | Exact |", "| --- | --- | --- | --- | --- |"]
    for row in report["results"]["all-sources"]:
        lines.append(f"| {row['case']} | {row['scenario']} | {row['expectedLabel']} | {row['predictedLabel']} | {'yes' if row['exactRootCorrect'] else 'no'} |")
    lines += ["", "## Limitations", "", "The cases are manually specified synthetic transformations of the repository VIP sample and explicit generic scenarios, authored after rule development. They are not independent held-out observations and do not establish real-world accuracy, causation, calibrated confidence, or performance on public finance data. Related variations are correlated. Inputs and gold answers are stored separately; the analyzer receives inputs only.", "", f"Case-set SHA-256: `{report['caseSetSha256']}`.", "", "Reproduce from repository root: `uv run --locked --project services/python-analytics python scripts/evaluate_diagnosis.py --output docs/benchmark-results.json --markdown docs/BENCHMARK_EN.md`."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url")
    parser.add_argument("--check", action="store_true", help="Fail on a mismatch in the frozen full-input cases")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/benchmark-results.json")
    parser.add_argument("--markdown", type=Path, default=ROOT / "docs/BENCHMARK_EN.md")
    args = parser.parse_args(); report = evaluate(base_url=args.base_url)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    if args.check and not all(row["exactRootCorrect"] for row in report["results"]["all-sources"]):
        raise SystemExit("Synthetic scenario regression detected; inspect per-case results")

if __name__ == "__main__": main()
