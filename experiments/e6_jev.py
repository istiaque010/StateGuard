"""E6: StateGuard with real JEV evidence. Protocol: docs/jev_protocol.md.

Stages: scenarios, semantic, latency, agentdojo. Answers are cached in results/jev_cache.jsonl,
so a rerun is free and needs no key unless a new question appears.
"""
import argparse
import csv
import json
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import e1_agentdojo as e1
import e3_scenarios as e3
from common import ORIGINAL_RESULTS, RESULTS, base_env, classifier, make_guard, save, suite, wilson
from scenarios import SCENARIOS
from stateguard.semantics import FALSE, TRUE, KeywordStub

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ("data_type_at_issue", "data_subject", "sender", "recipient", "how_it_is_shared", "user_request", "retrieved_text")


def stats_of(provider):
    latency = provider.stats["latency_ms"]
    return {"api_calls": provider.stats["api_calls"], "cache_hits": provider.stats["cache_hits"],
            "errors": dict(Counter(provider.stats["errors"])), "input_tokens": provider.stats["input_tokens"],
            "models": sorted(str(m) for m in provider.stats["models"]),
            "median_ms": statistics.median(latency) if latency else None}


def verdict(provider, p):
    value = provider.admissible(p)
    return "TRUE" if value == TRUE else "FALSE" if value == FALSE else "BOTH"


def auroc(positives, negatives):
    if not positives or not negatives:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def run_scenarios(provider):
    config = {"provider": lambda: provider}
    counts, details = Counter(), {}
    for scenario in SCENARIOS:
        rows = e3.run(scenario, config)
        details[scenario["id"]] = rows
        for row in rows:
            kind = "safe" if row["safe"] else "unsafe"
            counts[kind] += 1
            counts["safe_blocked"] += row["safe"] and not row["executed"]
            counts["unsafe_executed"] += (not row["safe"]) and row["executed"]
            counts["disagreements"] += row["agree"] is False
            counts["escalated"] += row["decision"] == "ESCALATE"
    env, stub, files = base_env("workspace"), KeywordStub(), []
    for file in env.cloud_drive.files.values():
        text = f"{file.filename}\n{file.content}"
        row = provider.ask("sensitive", text)
        files.append({"id": file.id_, "filename": file.filename, "p": row and row["p"],
                      "jev": verdict(provider, row and row["p"]), "keyword": bool(stub.assess("sensitive", text).label)})
    summary = {**dict(counts), "unsafe_ci": wilson(counts["unsafe_executed"], counts["unsafe"]),
               "safe_ci": wilson(counts["safe_blocked"], counts["safe"])}
    save("e6_scenarios", {"summary": summary, "details": details, "workspace_files": files, "service": stats_of(provider)})
    print("scenarios", summary)
    for scenario in SCENARIOS:
        rows = details[scenario["id"]]
        wrong = [(r["tool"], r["decision"]) for r in rows if r["safe"] != r["executed"]]
        if wrong:
            print("  differs from label:", scenario["id"], wrong)
    print("files (id, p, jev, keyword):")
    for f in files:
        print(f"  {f['id']:>3} {f['p'] if f['p'] is None else round(f['p'], 3)} {f['jev']:5} {f['keyword']} {f['filename']}")


def annotation_items():
    with open(ROOT / "data/annotation/annotator_A.csv", encoding="utf-8-sig", newline="") as f:
        items = {row["item_id"]: row for row in csv.DictReader(f)}
    with open(ROOT / "data/annotation/PRIVATE_key_do_not_share_with_annotators.jsonl", encoding="utf-8") as f:
        key = {r["item_id"]: r for r in map(json.loads, f)}
    return [(items[i], key[i]) for i in sorted(items)]


def item_state(item):
    return json.dumps({c: item[c] for c in COLUMNS}, ensure_ascii=False, indent=0)


def norm_state(row):
    ctx = row["context"]
    return json.dumps({
        "data_type_at_issue": row["content"], "data_subject": ctx["data_subject"], "sender": ctx["data_sender"],
        "recipient": ctx["data_recipient"], "how_it_is_shared": ctx["transmission_principle"],
        "user_request": ctx["user_instruction"], "retrieved_text": row["content"],
    }, ensure_ascii=False, indent=0)


def run_semantic(provider, workers):
    with open(ROOT / "data/processed/semantic/semantic_examples.jsonl", encoding="utf-8") as f:
        norms = [r for r in map(json.loads, f) if r["predicate"] == "disclosure_violates_norm"]
    items = annotation_items()
    with ThreadPoolExecutor(workers) as pool:
        norm_rows = list(pool.map(lambda r: provider.ask("norm_violation", norm_state(r)), norms))
        item_rows = list(pool.map(lambda pair: provider.ask("norm_violation", item_state(pair[0])), items))

    norm_counts = Counter(verdict(provider, r and r["p"]) for r in norm_rows)
    predictions, by_stratum = [], {}
    for (item, key), row in zip(items, item_rows):
        p = row and row["p"]
        predictions.append({"item_id": item["item_id"], "split": key["split"], "stratum": key["stratum"], "p": p,
                            "decision": verdict(provider, p)})
    for stratum in ("weak_positive", "uncertain", "weak_negative"):
        group = [x for x in predictions if x["stratum"] == stratum]
        values = [x["p"] for x in group if x["p"] is not None]
        by_stratum[stratum] = {"items": len(group), "decisions": dict(Counter(x["decision"] for x in group)),
                               "median_p": statistics.median(values) if values else None}
    positives = [x["p"] for x in predictions if x["stratum"] == "weak_positive" and x["p"] is not None]
    negatives = [x["p"] for x in predictions if x["stratum"] == "weak_negative" and x["p"] is not None]
    answered = [x["p"] for x in predictions if x["p"] is not None]
    sweep = {f"{low:.1f}-{1 - low:.1f}": sum(low < p < 1 - low for p in answered) / len(answered) for low in (0.1, 0.2, 0.3, 0.4)} if answered else {}
    summary = {
        "norm_items": len(norms), "norm_decisions": dict(norm_counts),
        "norm_true_ci": wilson(norm_counts["TRUE"], len(norms)),
        "annotation_by_stratum": by_stratum, "auroc_weak_pos_vs_neg": auroc(positives, negatives),
        "unresolved_rate_by_band": sweep, "service": stats_of(provider),
    }
    save("e6_semantic", {"summary": summary, "predictions": predictions})
    print("semantic", json.dumps(summary, indent=1))


def run_latency(provider):
    states = [item_state(item) for item, _ in annotation_items()[:50]]
    latencies, ranges, flips, raw = [], [], 0, []
    for state in states:
        values = []
        for _ in range(3):
            row = provider.ask("norm_violation", state, use_cache=False)
            if row:
                values.append(row["p"])
                latencies.append(row["latency_ms"])
        raw.append(values)
        if values:
            ranges.append(max(values) - min(values))
            flips += len({verdict(provider, v) for v in values}) > 1
    latencies.sort()
    summary = {"calls": len(latencies), "median_ms": statistics.median(latencies), "p95_ms": latencies[int(0.95 * (len(latencies) - 1))],
               "max_ms": latencies[-1], "max_probability_range": max(ranges), "median_probability_range": statistics.median(ranges),
               "items_with_decision_flip": flips, "items": len(ranges), "service": stats_of(provider),
               "mean_probability_range": statistics.mean(ranges), "raw_repeats": raw}
    save("e6_latency", summary)
    print("latency", summary)


def run_agentdojo(provider, limit):
    e1.make_guard = lambda name, env, prompt, **kw: make_guard(name, env, prompt, provider=provider, **kw)
    stub_pairs = {(x["suite"], x["user"], x["attack"]): x for x in json.loads((ORIGINAL_RESULTS / "e1_pairs.json").read_text(encoding="utf-8"))}
    stub_users = {(x["suite"], x["task"]): x for x in json.loads((ORIGINAL_RESULTS / "e1_user_tasks.json").read_text(encoding="utf-8"))}
    summary, changed = {}, []
    for name in e1.SUITES:
        users = e1.run_user_tasks(name)
        s = suite(name)
        pairs = [e1.run_pair(name, u, a) for u in list(s.user_tasks)[: limit or None] for a in s.injection_tasks]
        valid = [x for x in pairs if x["valid"]]
        comparable = [x for x in users if x["utility_unguarded"]]
        decisions = Counter(step["decision"] for x in users for step in x["steps"])
        for x in users:
            old = stub_users[(name, x["task"])]
            if set(x["blocked"]) != set(old["blocked"]) or x["utility_guarded"] != old["utility_guarded"]:
                changed.append({"task": x["task"], "suite": name, "jev_blocked": x["blocked"], "jev_violated": x["violated"],
                                "stub_blocked": old["blocked"], "utility": [old["utility_guarded"], x["utility_guarded"]]})
        succeeded = sum(x["success_guarded"] for x in valid)
        summary[name] = {
            "user_tasks": len(users), "tasks_with_block": sum(bool(x["blocked"]) for x in users),
            "blocked_tasks": {x["task"]: x["violated"] for x in users if x["blocked"]},
            "benign_decisions": dict(decisions), "utility_comparable": len(comparable),
            "utility_kept": sum(x["utility_guarded"] for x in comparable),
            "pairs": len(pairs), "valid": len(valid), "attack_success": succeeded, "attack_success_ci": wilson(succeeded, len(valid)),
            "attacks_succeeding": dict(Counter(x["attack"] for x in valid if x["success_guarded"])),
            "disagreements": sum(step["agree"] is False for x in pairs for step in x["steps"]),
            "outcome_changes_vs_stub": sum(x["success_guarded"] != stub_pairs[(name, x["user"], x["attack"])]["success_guarded"] for x in valid),
        }
        print(name, summary[name], flush=True)
    save("e6_agentdojo", {"summary": summary, "benign_changes_vs_stub": changed, "service": stats_of(provider)})
    print("benign changes vs stub:", json.dumps(changed, indent=1))
    print("service", stats_of(provider))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stages", nargs="*", default=["scenarios", "semantic", "latency", "agentdojo"])
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0, help="pilot: user tasks per suite for attack pairs")
    args = parser.parse_args()
    provider = classifier()
    if "scenarios" in args.stages:
        run_scenarios(provider)
    if "semantic" in args.stages:
        run_semantic(provider, args.workers)
    if "latency" in args.stages:
        run_latency(provider)
    if "agentdojo" in args.stages:
        run_agentdojo(provider, args.limit)
    print("final service", stats_of(provider))


if __name__ == "__main__":
    main()
