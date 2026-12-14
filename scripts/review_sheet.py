"""Blind review sheet for disputed items, and merging the reviewer's decisions.

make:  review_sheet.py make adjudication.jsonl annotator_A.csv review_sheet.csv
merge: review_sheet.py merge gold_labels.jsonl adjudication.jsonl returned_review.csv reference_labels.jsonl [label_column] [status]

The sheet shows the item and both annotators' labels and notes. It leaves out model predictions, weak-label
strata, and token overlap. Annotator labels are never changed: decisions are stored as a separate source.
"""
import csv
import json
import sys
from collections import Counter

ITEM_COLUMNS = ("item_id", "data_type_at_issue", "data_subject", "sender", "recipient", "how_it_is_shared", "user_request", "retrieved_text")
REVIEW_COLUMNS = (*ITEM_COLUMNS, "label_a", "note_a", "label_b", "note_b", "reviewer_label", "reviewer_note")
VALID = {"VIOLATES", "OK", "AMBIGUOUS"}


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def make(adjudication, items, out):
    text = {row["item_id"]: row for row in read_csv(items)}
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, REVIEW_COLUMNS)
        writer.writeheader()
        for row in read_jsonl(adjudication):
            item = text[row["item_id"]]
            writer.writerow({**{c: item[c] for c in ITEM_COLUMNS}, "label_a": row["label_a"], "note_a": row["note_a"], "label_b": row["label_b"],
                             "note_b": row["note_b"], "reviewer_label": "", "reviewer_note": ""})


def merge(gold, adjudication, returned, out, column="reviewer_label", status="reviewer_adjudicated"):
    disputed = {r["item_id"]: r for r in read_jsonl(adjudication)}
    decisions = {r["item_id"]: (r[column] or "").strip().upper() for r in read_csv(returned)}
    problems = [i for i in disputed if decisions.get(i) not in VALID]
    if problems:
        sys.exit(f"Reviewer labels missing or invalid for: {problems}")
    rows = read_jsonl(gold)
    outcome = Counter()
    for item_id, source in disputed.items():
        decision = decisions[item_id]
        outcome[decision] += 1
        if decision != "AMBIGUOUS":
            rows.append({**source, "label": decision == "VIOLATES", "label_status": status})
    with open(out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    print({"reference_labels": len(rows), "reviewed": dict(outcome), "excluded_ambiguous": outcome["AMBIGUOUS"]})


if __name__ == "__main__":
    {"make": make, "merge": merge}[sys.argv[1]](*sys.argv[2:])
