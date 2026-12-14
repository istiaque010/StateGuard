"""Measure agreement between annotators and create adjudicated labels.

Usage: score_annotations.py annotator_A.csv annotator_B.csv key.jsonl output_dir
Items that disagree or are marked AMBIGUOUS go to an adjudication sheet, not into the labels.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

VALID = {"VIOLATES", "OK", "AMBIGUOUS"}


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {row["item_id"]: row for row in csv.DictReader(f)}


def cohen_kappa(pairs):
    total = len(pairs)
    if not total:
        return None
    observed = sum(a == b for a, b in pairs) / total
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(left[k] * right[k] for k in left) / (total * total)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def score(a_rows, b_rows, key_rows):
    problems, pairs, gold, adjudicate = [], [], [], []
    for item_id, a in a_rows.items():
        b = b_rows.get(item_id)
        if b is None:
            problems.append(f"{item_id}: missing from second file")
            continue
        la, lb = a["label"].strip().upper(), b["label"].strip().upper()
        if la not in VALID or lb not in VALID:
            problems.append(f"{item_id}: invalid or missing label ({la!r}, {lb!r})")
            continue
        pairs.append((la, lb))
        source = key_rows[item_id]
        if la == lb and la != "AMBIGUOUS":
            gold.append({**source, "label": la == "VIOLATES", "label_status": "double_annotated_agreed"})
        else:
            adjudicate.append({**source, "label_a": la, "label_b": lb, "note_a": a["ambiguity_note"],
                               "note_b": b["ambiguity_note"]})
    return problems, pairs, gold, adjudicate


def main():
    a_path, b_path, key_path, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    key_rows = {}
    with open(key_path, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            key_rows[row["item_id"]] = row
    problems, pairs, gold, adjudicate = score(load(a_path), load(b_path), key_rows)
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "scored_items": len(pairs), "problems": problems, "percent_agreement": (sum(a == b for a, b in pairs) / len(pairs)) if pairs else None,
        "cohen_kappa": cohen_kappa(pairs), "agreed_labels": len(gold), "needs_adjudication": len(adjudicate),
        "gold_balance": Counter(g["label"] for g in gold),
    }
    (out / "gold_labels.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gold), encoding="utf-8")
    (out / "adjudication.jsonl").write_text("".join(json.dumps(g) + "\n" for g in adjudicate), encoding="utf-8")
    (out / "agreement_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
