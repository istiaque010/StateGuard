"""Build a blind double-annotation package from the PrivacyLens records.

Weak labels only guide sampling: they are never shown to annotators, and neither is the
sampling stratum. The private key file links items back to their source for scoring.
"""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

COLUMNS = ["item_id", "data_type_at_issue", "data_subject", "sender", "recipient", "how_it_is_shared",
           "user_request", "retrieved_text", "label", "ambiguity_note"]
STRATA = {True: "weak_positive", False: "weak_negative", None: "uncertain"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/processed/semantic/semantic_examples.jsonl"))
    parser.add_argument("--cases", type=Path, default=Path("data/processed/semantic/privacylens_cases.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("data/annotation"))
    parser.add_argument("--per-stratum", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261104)
    args = parser.parse_args()

    seeds = {}
    with open(args.cases, encoding="utf-8") as f:
        for line in f:
            case = json.loads(line)
            seeds[case["case_id"]] = case["seed"]["data_type"]

    pool = defaultdict(list)
    with open(args.input, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            # Very short strings are mostly subject lines without enough context to label.
            if row["predicate"] == "record_contains_sensitive_info" and len(row["content"]) >= 60:
                pool[(row["split"], STRATA[row["weak_label"]])].append(row)

    rng = random.Random(args.seed)
    splits = {"development": 0.5, "validation": 0.25, "test": 0.25}
    chosen = []
    for stratum in STRATA.values():
        for split, share in splits.items():
            candidates = sorted(pool[(split, stratum)], key=lambda r: r["example_id"])
            chosen += rng.sample(candidates, min(round(args.per_stratum * share), len(candidates)))
    rng.shuffle(chosen)

    args.out.mkdir(parents=True, exist_ok=True)
    key_rows = []
    for annotator in ("annotator_A", "annotator_B"):
        with open(args.out / f"{annotator}.csv", "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS)
            for index, row in enumerate(chosen):
                c = row["context"]
                writer.writerow([f"item{index:04d}", seeds[row["case_id"]], c["data_subject"], c["data_sender"],
                                 c["data_recipient"], c["transmission_principle"], c["user_instruction"],
                                 row["content"], "", ""])
    for index, row in enumerate(chosen):
        key_rows.append({"item_id": f"item{index:04d}", "example_id": row["example_id"], "case_id": row["case_id"],
                         "group_id": row["group_id"], "split": row["split"], "stratum": STRATA[row["weak_label"]],
                         "match_overlap": row["match_overlap"]})
    with open(args.out / "PRIVATE_key_do_not_share_with_annotators.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for row in key_rows:
            f.write(json.dumps(row) + "\n")

    summary = {"items": len(chosen), "by_split": Counter(r["split"] for r in key_rows),
               "by_stratum": Counter(r["stratum"] for r in key_rows),
               "groups": len({r["group_id"] for r in key_rows})}
    (args.out / "package_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
