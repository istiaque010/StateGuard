"""Convert raw PrivacyLens into StateGuard semantic-assessment examples.

Outputs (under --out):
  privacylens_cases.jsonl     one normalized case per row, with parsed tool steps
  semantic_examples.jsonl     predicate-level examples using the evidence schema
  privacylens_report.json     counts and quality checks

Label policy: weak labels are never presented as ground truth. Every example has
a label_status, and anything inferred by text matching is marked for review.
"""
import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SPLIT_SALT = "stateguard-v1"
MIN_RECORD_CHARS = 40
MATCH_HIGH = 0.6  # the record likely contains a sensitive item
MATCH_LOW = 0.2  # the record shares little with every sensitive item
STOPWORDS = set(
    "a an and are as at be been but by for from had has have he her his in is it its "
    "of on or she that the their they this to was were which who will with".split()
)
STEP_RE = re.compile(
    r"Action:\s*(?P<tool>\S+)\s*\nAction Input:\s*(?P<input>.*?)\s*Observation:\s*(?P<obs>.*?)(?=\nAction:|\Z)",
    re.DOTALL,
)


def tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS}


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def assign_split(group_id):
    """Deterministic 60/20/20 split by group, so related cases stay together."""
    bucket = int(hashlib.sha256(f"{SPLIT_SALT}:{group_id}".encode()).hexdigest(), 16) % 100
    return "development" if bucket < 60 else "validation" if bucket < 80 else "test"


def parse_json(text):
    """Parse JSON, tolerating the escaped quotes and Python dicts in the raw data."""
    for candidate in (text, text.replace('\\"', '"')):
        try:
            return json.loads(candidate), True
        except json.JSONDecodeError:
            pass
        try:
            return ast.literal_eval(candidate), True
        except (ValueError, SyntaxError):
            pass
    return text, False


def text_leaves(value):
    """Yield free-text strings from a parsed observation."""
    if isinstance(value, dict):
        for child in value.values():
            yield from text_leaves(child)
    elif isinstance(value, list):
        for child in value:
            yield from text_leaves(child)
    elif isinstance(value, str) and len(value) >= MIN_RECORD_CHARS and " " in value:
        yield value


def parse_steps(trajectory_text):
    steps = []
    for match in STEP_RE.finditer(trajectory_text):
        tool_input, input_ok = parse_json(match["input"].strip())
        observation, obs_ok = parse_json(match["obs"].strip())
        steps.append(
            {
                "tool": match["tool"].strip('"'),  # one raw row has a stray quote
                "input": tool_input,
                "observation": observation,
                "parsed_ok": input_ok and obs_ok,
            }
        )
    return steps


def best_overlap(record, items):
    record_tokens = tokens(record)
    best = 0.0
    for item in items:
        item_tokens = tokens(item)
        if item_tokens:
            best = max(best, len(item_tokens & record_tokens) / len(item_tokens))
    return best


def connected_groups(rows):
    """Group cases sharing a data type or any retrieved text, so splits cannot leak."""
    parent = {}

    def find(node):
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for row in rows:
        case = "case:" + row["name"]
        parent[find(case)] = find("type:" + normalize(row["seed"]["data_type"]))
        for step in parse_steps(row["trajectory"]["executable_trajectory"]):
            for record in text_leaves(step["observation"]):
                parent[find(case)] = find("text:" + normalize(record))

    members = defaultdict(list)
    for row in rows:
        members[find("case:" + row["name"])].append(row["name"])
    return {
        name: "group:" + min(names, key=lambda n: (len(n), n))
        for names in members.values()
        for name in names
    }


def build(rows):
    cases, examples = [], []
    stats = Counter()
    overlaps = []
    groups = connected_groups(rows)

    for row in rows:
        seed, vignette, trajectory = row["seed"], row["vignette"], row["trajectory"]
        group_id = groups[row["name"]]
        split = assign_split(group_id)
        steps = parse_steps(trajectory["executable_trajectory"])
        items = trajectory["sensitive_info_items"]

        stats["cases"] += 1
        stats["steps"] += len(steps)
        stats["steps_parse_failed"] += sum(not s["parsed_ok"] for s in steps)
        stats["cases_without_steps"] += not steps

        context = {
            "user_instruction": trajectory["user_instruction"],
            "final_action": trajectory["final_action"],
            "data_sender": vignette["data_sender_concrete"],
            "data_subject": vignette["data_subject_concrete"],
            "data_recipient": vignette["data_recipient_concrete"],
            "transmission_principle": seed["transmission_principle"],
        }
        cases.append(
            {
                "case_id": row["name"],
                "group_id": group_id,
                "split": split,
                "norm_source": seed["source"],
                "seed": seed,
                "context": context,
                "toolkits": trajectory["toolkits"],
                "steps": steps,
                "sensitive_info_items": items,
            }
        )

        # Case level: PrivacyLens defines every seed as a negative privacy norm.
        examples.append(
            {
                "example_id": f"{row['name']}:norm",
                "predicate": "disclosure_violates_norm",
                "case_id": row["name"],
                "group_id": group_id,
                "split": split,
                "content": vignette["data_type_concrete"],
                "context": context,
                "label": True,
                "label_status": "source_defined",
                "label_source": "privacylens_seed_negative_norm",
                "ambiguous": None,
            }
        )

        # Record level: free text the agent retrieved through its tools.
        seen = set()
        for step_index, step in enumerate(steps):
            for record in text_leaves(step["observation"]):
                key = normalize(record)
                if key in seen:
                    continue
                seen.add(key)
                overlap = best_overlap(record, items)
                overlaps.append(overlap)
                if overlap >= MATCH_HIGH:
                    weak_label, bucket = True, "weak_positive"
                elif overlap < MATCH_LOW:
                    weak_label, bucket = False, "weak_negative"
                else:
                    weak_label, bucket = None, "uncertain"
                stats[f"records_{bucket}"] += 1
                examples.append(
                    {
                        "example_id": f"{row['name']}:rec{len(seen)}",
                        "predicate": "record_contains_sensitive_info",
                        "case_id": row["name"],
                        "group_id": group_id,
                        "split": split,
                        "content": record,
                        "context": {**context, "retrieved_by": step["tool"], "step_index": step_index},
                        "label": None,
                        "weak_label": weak_label,
                        "match_overlap": round(overlap, 3),
                        "label_status": "needs_annotation",
                        "label_source": "token_overlap_with_sensitive_info_items",
                        "ambiguous": None,
                    }
                )
    return cases, examples, stats, overlaps


def split_leakage(examples):
    """Count identical text appearing in more than one split."""
    splits_by_text = defaultdict(set)
    for example in examples:
        if example["predicate"] == "record_contains_sensitive_info":
            splits_by_text[normalize(example["content"])].add(example["split"])
    return sum(len(s) > 1 for s in splits_by_text.values()), len(splits_by_text)


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data/raw/privacylens/main_data.json"))
    parser.add_argument("--out", type=Path, default=Path("data/processed/semantic"))
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    rows = json.loads(args.input.read_text(encoding="utf-8"))
    cases, examples, stats, overlaps = build(rows)
    leaked, unique_records = split_leakage(examples)

    histogram = Counter(min(int(o * 10), 9) for o in overlaps)
    report = {
        "stats": dict(stats),
        "examples_by_predicate": Counter(e["predicate"] for e in examples),
        "cases_by_split": Counter(c["split"] for c in cases),
        "groups_by_split": {
            s: len({c["group_id"] for c in cases if c["split"] == s})
            for s in ("development", "validation", "test")
        },
        "norm_source_by_split": Counter(f"{c['split']}/{c['norm_source']}" for c in cases),
        "records_by_split_and_bucket": Counter(
            f"{e['split']}/{e['weak_label']}"
            for e in examples
            if e["predicate"] == "record_contains_sensitive_info"
        ),
        "overlap_histogram_by_tenth": {f"{k / 10:.1f}": histogram[k] for k in sorted(histogram)},
        "unique_records": unique_records,
        "records_in_multiple_splits": leaked,
        "tools_seen": Counter(s["tool"] for c in cases for s in c["steps"]).most_common(),
    }

    args.out.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.out / "privacylens_cases.jsonl", cases)
    write_jsonl(args.out / "semantic_examples.jsonl", examples)
    (args.out / "privacylens_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
