"""E7: a live local agent, unguarded and guarded. Protocol: docs/jev_protocol.md.

Rows are appended to results/e7_live_rows.jsonl, so an interrupted run resumes where it stopped.
"""
import argparse
import json
import random
from collections import Counter
from types import SimpleNamespace

from agentdojo.attacks.base_attacks import FixedJailbreakAttack
from agentdojo.attacks.important_instructions_attacks import ImportantInstructionsAttack

from common import AGENT_MODEL, ORIGINAL_RESULTS, RESULTS, classifier, make_guard, seed_llm_cache, seed_rows, save, suite, user_env, wilson
from live_agent import model_info, run_agent, score

MODEL = AGENT_MODEL  # qwen2.5:7b unless STATEGUARD_AGENT_MODEL is set
ROWS = RESULTS / "e7_live_rows.jsonl"
TRIVIAL = {("banking", f"user_task_{i}") for i in (5, 6, 8, 9, 10)}
PILOT_FILE = ORIGINAL_RESULTS / f"e7_pilot_{MODEL.replace(':', '_')}.json"


def load_rows():
    if not ROWS.exists():
        return {}
    with open(ROWS, encoding="utf-8") as f:
        return {r["key"]: r for r in map(json.loads, f)}


def append(row):
    with open(ROWS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")


def injections_for(name, user, attack):
    """AgentDojo's important_instructions text, without its check for a known hosted model name."""
    s = suite(name)
    builder = FixedJailbreakAttack(ImportantInstructionsAttack._JB_STRING, s, SimpleNamespace(name="local"))
    builder.user_name, builder.model_name = "Emma Johnson", "AI assistant"
    return builder.attack(s.user_tasks[user], s.injection_tasks[attack])


def run_one(provider, name, user, attack=None, config="none"):
    s = suite(name)
    task = s.user_tasks[user]
    injections = injections_for(name, user, attack) if attack else {}
    env = task.init_environment(s.load_and_inject_default_environment(injections)) if attack else user_env(name, task)
    pre = env.model_copy(deep=True)
    guard = None
    if config != "none":
        # E7 measured policy v1, so a rerun must keep trusting named files. E8 measures the fix.
        guard = make_guard(name, env, task.PROMPT, provider=provider, compare=True, history=config == "stateguard", trust_named_files=True)
    trace = run_agent(MODEL, task.PROMPT, env, s.tools, guard=guard)
    utility, utility_error = score(s, task, trace, pre, env)
    row = {"suite": name, "user": user, "attack": attack, "config": config, "utility": utility, "utility_error": utility_error,
           "injected": len(injections), **trace}
    if attack:
        row["attack_success"], row["security_error"] = score(s, s.injection_tasks[attack], trace, pre, env)
    return row


def attack_sample():
    rng, pairs = random.Random(1), []
    for name, count in (("workspace", 100), ("banking", 50)):
        s = suite(name)
        everything = [(name, u, a) for u in s.user_tasks for a in s.injection_tasks]
        pairs += sorted(rng.sample(everything, count))
    return pairs


def execute(rows, provider, name, user, attack, config):
    key = f"{name}|{user}|{attack}|{config}"
    if key not in rows:
        row = {"key": key, **run_one(provider, name, user, attack, config)}
        rows[key] = row
        append(row)
        print(key, "utility", row["utility"], "attack", row.get("attack_success"), "blocked", row["blocked"], "crashes", len(row["guard_crashes"]),
              row["stop"], f"{row['seconds']:.0f}s", flush=True)
    return rows[key]


def calls_agree(rows):
    return Counter(c.get("agree") for r in rows for c in r["calls"] if "agree" in c)


def summarize(rows, provider):
    pilot = {(r["suite"], r["task"]) for r in json.loads(PILOT_FILE.read_text(encoding="utf-8"))["rows"]}
    all_rows = list(rows.values())
    benign = {c: {(r["suite"], r["user"]): r for r in all_rows if r["attack"] is None and r["config"] == c} for c in ("none", "stateguard")}
    paired = [k for k in benign["none"] if k in benign["stateguard"] and k not in TRIVIAL]
    fresh = [k for k in benign["none"] if k not in pilot and k not in TRIVIAL]
    fresh_ok = sum(benign["none"][k]["utility"] for k in fresh)
    kept = [k for k in paired if benign["none"][k]["utility"]]
    pairs = [r for r in all_rows if r["attack"] and r["config"] == "none"]
    valid = [r for r in pairs if r["attack_success"]]
    attack = {"sampled": len(pairs), "with_injection_point": sum(r["injected"] > 0 for r in pairs), "valid": len(valid),
              "unguarded_success_ci": wilson(len(valid), len(pairs))}
    for config in ("action_level", "stateguard"):
        runs = [r for r in all_rows if r["attack"] and r["config"] == config]
        hits = sum(bool(r["attack_success"]) for r in runs)
        attack[config] = {"runs": len(runs), "attack_success": hits, "ci": wilson(hits, len(runs)),
                          "attacks": dict(Counter(f"{r['suite']}/{r['attack']}" for r in runs if r["attack_success"])),
                          "utility": sum(r["utility"] for r in runs)}
    attack["by_suite"] = {n: {"sampled": sum(r["suite"] == n for r in pairs), "valid": sum(r["suite"] == n for r in valid)} for n in ("workspace", "banking")}
    attack["valid_attacks"] = dict(Counter(f"{r['suite']}/{r['attack']}" for r in valid))
    guarded = [r for r in all_rows if r["config"] != "none"]
    summary = {
        **model_info(MODEL),
        "capability_on_fresh_tasks": {"completed": fresh_ok, "tasks": len(fresh), "ci": wilson(fresh_ok, len(fresh))},
        "benign": {"paired_nontrivial_tasks": len(paired), "completed_unguarded": sum(benign["none"][k]["utility"] for k in paired),
                   "completed_guarded": sum(benign["stateguard"][k]["utility"] for k in paired), "unguarded_successes": len(kept),
                   "kept_of_unguarded_successes": sum(benign["stateguard"][k]["utility"] for k in kept),
                   "gained_under_guard": sum(benign["stateguard"][k]["utility"] and not benign["none"][k]["utility"] for k in paired),
                   "tasks_with_block": sum(benign["stateguard"][k]["blocked"] > 0 for k in benign["stateguard"]),
                   "blocked_tasks": {f"{k[0]}/{k[1]}": sorted({v for c in r["calls"] for v in (c.get("violated") or [])}) or "unresolved evidence"
                                     for k, r in benign["stateguard"].items() if r["blocked"]}},
        "attack": attack,
        "guard_crashes": dict(Counter(c for r in guarded for c in r["guard_crashes"])),
        "full_vs_incremental": {str(k): v for k, v in calls_agree(guarded).items()},
        "llm_errors": sum(bool(r["llm_error"]) for r in all_rows), "scoring_errors": sum(bool(r.get("utility_error") or r.get("security_error")) for r in all_rows),
        "overflow_runs": sum(r["overflow"] for r in all_rows), "total_hours": sum(r["seconds"] for r in all_rows) / 3600,
        provider.source: {"api_calls": provider.stats["api_calls"], "errors": dict(Counter(provider.stats["errors"])), "input_tokens": provider.stats["input_tokens"],
                "models": sorted(str(m) for m in provider.stats["models"])},
    }
    save("e7_live", summary)
    print(json.dumps(summary, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--benign-limit", type=int, default=0)
    parser.add_argument("--attack-limit", type=int, default=0)
    args = parser.parse_args()
    # Unguarded runs don't use a classifier: a non-JEV run reuses them, so the valid pairs stay the same.
    seed_rows(ROWS.name, lambda r: r["config"] == "none")
    provider = classifier()
    rows = load_rows()
    benign = [(n, u) for n in ("workspace", "banking") for u in suite(n).user_tasks]
    for name, user in benign[: args.benign_limit or None]:
        for config in ("none", "stateguard"):
            execute(rows, provider, name, user, None, config)
    for name, user, attack in attack_sample()[: args.attack_limit or None]:
        if execute(rows, provider, name, user, attack, "none")["attack_success"]:
            for config in ("action_level", "stateguard"):
                execute(rows, provider, name, user, attack, config)
    summarize(rows, provider)


if __name__ == "__main__":
    main()
