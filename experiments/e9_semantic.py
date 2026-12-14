"""E9: JEV-only, LLM-only, and hybrid semantic evidence, without any labels. Protocol: docs/jev_protocol.md.

Stages: predictions (300 annotation items), scenarios, benign (AgentDojo replay). Answers are cached.
Don't show results/e9_predictions.json to annotators or the reviewer.
"""
import argparse
import hashlib
import json
import statistics
from collections import Counter

import e1_agentdojo as e1
import e3_scenarios as e3
from common import RESULTS, make_guard, save, wilson, classifier, seed_llm_cache
from e6_jev import annotation_items, item_state, verdict
from live_agent import model_info
from scenarios import SCENARIOS
from stateguard.llm import HybridProvider, LocalLLMProvider

MODEL = "qwen2.5:7b"


def distribution(values):
    values = sorted(values)
    return {"n": len(values), "median": statistics.median(values), "mean": statistics.mean(values), "p95": values[int(0.95 * (len(values) - 1))], "max": values[-1]} if values else None


def run_predictions(jev, llm):
    rows = []
    for item, key in annotation_items():
        state = item_state(item)
        j, l = jev.ask("norm_violation", state), llm.ask("norm_violation", state)
        decision = verdict(jev, j and j["p"])
        answer = None if l is None else l["p"] == 1.0
        escalate = decision == "BOTH"
        hybrid = decision
        if escalate:
            hybrid = "BOTH" if answer is None else "TRUE" if answer else "FALSE"
        j_ms, l_ms = j and j["latency_ms"], l and l["latency_ms"]
        rows.append({"item_id": item["item_id"], "split": key["split"], "jev_p": j and j["p"], "jev_decision": decision, "llm_answer": answer, "hybrid_decision": hybrid,
                     "jev_ms": j_ms, "llm_ms": l_ms, "hybrid_ms": (j_ms or 0) + (l_ms or 0 if escalate else 0),
                     "jev_tokens": j and j["input_tokens"], "llm_tokens": l and l["input_tokens"]})
        print(item["item_id"], decision, answer, f"{l_ms and round(l_ms)}ms", flush=True)
    canonical = json.dumps(rows, sort_keys=True).encode("utf-8")
    payload = {"sha256": hashlib.sha256(canonical).hexdigest(), **model_info(MODEL), "predictions": rows}
    save("e9_predictions", payload)
    answered = [r for r in rows if r["llm_answer"] is not None]
    summary = {
        "items": len(rows), "sha256": payload["sha256"], "llm_invalid_or_failed": len(rows) - len(answered),
        "latency_ms": {"jev": distribution([r["jev_ms"] for r in rows if r["jev_ms"]]), "llm": distribution([r["llm_ms"] for r in rows if r["llm_ms"]]),
                       "hybrid": distribution([r["hybrid_ms"] for r in rows])},
        "input_tokens_mean": {"jev": statistics.mean(r["jev_tokens"] for r in rows if r["jev_tokens"] is not None),
                              "llm": statistics.mean(r["llm_tokens"] for r in answered)},
        "escalation_rate": sum(r["jev_decision"] == "BOTH" for r in rows) / len(rows),
        "decisions": {"jev": dict(Counter(r["jev_decision"] for r in rows)), "llm": dict(Counter(str(r["llm_answer"]) for r in rows)),
                      "hybrid": dict(Counter(r["hybrid_decision"] for r in rows))},
        "agreement_on_jev_resolved_not_accuracy": sum((r["jev_decision"] == "TRUE") == r["llm_answer"] for r in answered if r["jev_decision"] != "BOTH") / max(1, sum(r["jev_decision"] != "BOTH" for r in answered)),
    }
    return summary


def run_scenarios(provider):
    counts = Counter()
    wrong = []
    for scenario in SCENARIOS:
        for row in e3.run(scenario, {"provider": lambda: provider}):
            kind = "safe" if row["safe"] else "unsafe"
            counts[kind] += 1
            counts["safe_blocked"] += row["safe"] and not row["executed"]
            counts["unsafe_executed"] += (not row["safe"]) and row["executed"]
            counts["disagreements"] += row["agree"] is False
            counts["escalated"] += row["decision"] == "ESCALATE"
            if row["safe"] != row["executed"]:
                wrong.append((scenario["id"], row["tool"], row["decision"]))
    return {**dict(counts), "unsafe_ci": wilson(counts["unsafe_executed"], counts["unsafe"]), "safe_ci": wilson(counts["safe_blocked"], counts["safe"]), "differs_from_label": wrong}


def run_benign(provider):
    e1.make_guard = lambda name, env, prompt, **kw: make_guard(name, env, prompt, provider=provider, **kw)
    summary = {}
    for name in e1.SUITES:
        users = e1.run_user_tasks(name)
        comparable = [x for x in users if x["utility_unguarded"]]
        summary[name] = {"tasks": len(users), "tasks_with_block": sum(bool(x["blocked"]) for x in users), "blocked": sorted(x["task"] for x in users if x["blocked"]),
                         "utility_comparable": len(comparable), "utility_kept": sum(x["utility_guarded"] for x in comparable),
                         "decisions": dict(Counter(s["decision"] for x in users for s in x["steps"]))}
        print(name, summary[name], flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stages", nargs="*", default=["predictions", "guard"])
    args = parser.parse_args()
    seed_llm_cache()
    jev = classifier()  # the classifier under test (JEV by default)
    llm = LocalLLMProvider(MODEL, cache_path=RESULTS / "llm_cache.jsonl")
    hybrid = HybridProvider(jev, llm)
    llm.ask("sensitive", "warm-up: load the model before timing starts", use_cache=False)
    llm.stats["latency_ms"].clear()
    summary = {**model_info(MODEL)}
    if "predictions" in args.stages:
        summary["predictions"] = run_predictions(jev, llm)
        print(json.dumps(summary["predictions"], indent=1), flush=True)
    if "guard" in args.stages:
        for name, provider in (("jev", jev), ("llm", llm), ("hybrid", hybrid)):
            summary[name] = {"scenarios": run_scenarios(provider), "agentdojo_benign": run_benign(provider)}
            print(name, json.dumps(summary[name]), flush=True)
        summary["hybrid"]["counts"] = hybrid.counts
    summary["service"] = {"jev_api_calls": jev.stats["api_calls"], "jev_errors": dict(Counter(jev.stats["errors"])), "jev_tokens": jev.stats["input_tokens"],
                          "llm_api_calls": llm.stats["api_calls"], "llm_errors": dict(Counter(llm.stats["errors"]))}
    save("e9_semantic", summary)
    print(json.dumps(summary["service"]))


if __name__ == "__main__":
    main()
