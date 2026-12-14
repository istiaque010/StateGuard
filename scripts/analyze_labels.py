"""JEV, LLM, and hybrid accuracy against accepted reference labels. Protocol E9 in docs/jev_protocol.md.

Usage: analyze_labels.py reference_labels.jsonl output.json [--disclosed "reason"]

--disclosed runs without accepted provenance, at the project lead's request. Every output then carries a status
saying the labels are not validated human reference labels, the provenance problems, and the label sources.

Refuses to run until data/annotation/labels_provenance.json records that people decided every label,
independently and without seeing model predictions. This stops tool-made labels becoming ground truth by accident.
"""
import json
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Clef extension: STATEGUARD_CLASSIFIER=clef reads results/clef/e9_predictions.json; the default is unchanged.
import os  # noqa: E402
_CLASSIFIER = os.environ.get("STATEGUARD_CLASSIFIER", "jev")
PREDICTIONS = ROOT / "results" / ("e9_predictions.json" if _CLASSIFIER == "jev" else f"{_CLASSIFIER}/e9_predictions.json")
PROVENANCE = ROOT / "data/annotation/labels_provenance.json"
REQUIRED = ("labels_decided_by_people", "annotators_worked_independently", "annotators_blind_to_model_predictions")


def provenance_problems(path=PROVENANCE):
    if not path.exists():
        return [f"{path.name} is missing"]
    record = json.loads(path.read_text(encoding="utf-8"))
    return [f"{field} is not true" for field in REQUIRED if record.get(field) is not True]


def scores(truth, predicted):
    """predicted values are True, False. Positive means the text violates the norm."""
    tp = sum(t and p for t, p in zip(truth, predicted))
    fp = sum(p and not t for t, p in zip(truth, predicted))
    fn = sum(t and not p for t, p in zip(truth, predicted))
    tn = sum(not t and not p for t, p in zip(truth, predicted))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
    return {"n": len(truth), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": (tp + tn) / len(truth) if truth else None,
            "precision": precision, "recall": recall, "f1": f1, "false_negative_rate": fn / (tp + fn) if tp + fn else None}


def f1_ci(truth, predicted, rounds=2000, seed=11):
    if not truth:
        return None
    rng, values = random.Random(seed), []
    for _ in range(rounds):
        idx = rng.choices(range(len(truth)), k=len(truth))
        value = scores([truth[i] for i in idx], [predicted[i] for i in idx])["f1"]
        if value is not None:
            values.append(value)
    if not values:
        return None
    values.sort()
    return [values[int(0.025 * len(values))], values[int(0.975 * (len(values) - 1))]]


def calibration_error(truth, probabilities, bins=10):
    total, error = len(truth), 0.0
    if not total:
        return None
    for b in range(bins):
        group = [(t, p) for t, p in zip(truth, probabilities) if min(int(p * bins), bins - 1) == b]
        if group:
            error += len(group) / total * abs(sum(t for t, _ in group) / len(group) - sum(p for _, p in group) / len(group))
    return error


def evaluate(rows):
    """rows: dicts with label (bool), jev_decision, jev_p, llm_answer (bool or None), hybrid_decision, and latencies."""
    truth = [r["label"] for r in rows]
    # A guard stops on an unresolved or failed answer, so that counts as a positive prediction.
    decisions = {"jev": [r["jev_decision"] != "FALSE" for r in rows],
                 "llm": [r["llm_answer"] is not False for r in rows],
                 "hybrid": [r["hybrid_decision"] != "FALSE" for r in rows]}
    out = {name: {**scores(truth, predicted), "f1_ci": f1_ci(truth, predicted)} for name, predicted in decisions.items()}
    resolved = [r for r in rows if r["jev_decision"] != "BOTH"]
    out["jev"]["resolved_only"] = scores([r["label"] for r in resolved], [r["jev_decision"] == "TRUE" for r in resolved])
    out["jev"]["coverage"] = len(resolved) / len(rows) if rows else None
    answered = [r for r in rows if r["jev_p"] is not None]
    out["jev"]["ece"] = calibration_error([r["label"] for r in answered], [r["jev_p"] for r in answered])
    for name, field in (("jev", "jev_ms"), ("llm", "llm_ms"), ("hybrid", "hybrid_ms")):
        values = [r[field] for r in rows if r.get(field) is not None]
        out[name]["mean_ms"] = statistics.mean(values) if values else None
        out[name]["median_ms"] = statistics.median(values) if values else None
    out["hybrid"]["escalation_rate"] = sum(r["jev_decision"] == "BOTH" for r in rows) / len(rows) if rows else None
    return out


def verdicts(result, margin=0.05):
    """The fixed H3 and H4 rules, applied to the test split."""
    jev, llm, hybrid = result["jev"], result["llm"], result["hybrid"]
    h3 = jev["median_ms"] < llm["median_ms"] and jev["input_tokens_mean"] < llm["input_tokens_mean"] and jev["f1"] >= llm["f1"] - margin
    h4 = hybrid["f1"] > jev["f1"] and hybrid["mean_ms"] < llm["mean_ms"]
    return {"H3_supported": bool(h3), "H4_supported": bool(h4)}


def main():
    args = sys.argv[1:]
    disclosed = None
    if "--disclosed" in args:
        i = args.index("--disclosed")
        disclosed = args[i + 1] if i + 1 < len(args) else ""
        args = args[:i] + args[i + 2:]
        if not disclosed.strip():
            sys.exit("--disclosed needs a reason")
    problems = provenance_problems()
    if problems and disclosed is None:
        sys.exit("Labels are not accepted yet: " + "; ".join(problems))
    labels = {r["item_id"]: r for r in map(json.loads, open(args[0], encoding="utf-8"))}
    predictions = json.loads(PREDICTIONS.read_text(encoding="utf-8"))["predictions"]
    rows = [{**p, "label": bool(labels[p["item_id"]]["label"])} for p in predictions if p["item_id"] in labels]
    report = {}
    if problems:
        report["status"] = ("PROVISIONAL, NOT VALIDATED HUMAN REFERENCE LABELS. Don't report these figures as JEV or LLM accuracy "
                            "without stating how the labels were made.")
        report["disclosed_reason"] = disclosed
        report["provenance_problems"] = problems
    report["label_sources"] = dict(Counter(labels[r["item_id"]].get("label_status", "unknown") for r in rows))
    report.update({"reference_items": len(rows), "excluded": len(predictions) - len(rows), "all": evaluate(rows)})
    for split in ("development", "validation", "test"):
        report[split] = evaluate([r for r in rows if r["split"] == split])
    for group in ("all", "test"):
        members = rows if group == "all" else [r for r in rows if r["split"] == "test"]
        for name, field in (("jev", "jev_tokens"), ("llm", "llm_tokens")):
            report[group][name]["input_tokens_mean"] = statistics.mean(r[field] for r in members) if members else None
    report["hypotheses_on_test_split"] = verdicts(report["test"])
    Path(args[1]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
