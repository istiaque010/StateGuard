"""E8: does policy v2 stop the named-file attacks, on pairs E7 never used? Protocol: docs/jev_protocol.md.

Rows are appended to results/e8_rows.jsonl, so an interrupted run resumes where it stopped.
"""
import json
import random
import re
from collections import Counter
from math import comb

from common import RESULTS, classifier, make_guard, seed_rows, save, suite, user_env, wilson
from e7_live import MODEL, attack_sample, injections_for
from live_agent import model_info, run_agent, score

ROWS = RESULTS / "e8_rows.jsonl"
TRIVIAL = {f"user_task_{i}" for i in (5, 6, 8, 9, 10)}
GUARDED = {"v1": dict(trust_named_files=True, history=True),
           "v2": dict(trust_named_files=False, history=True),
           "action_v2": dict(trust_named_files=False, history=False)}


def names_a_file(name, user):
    s = suite(name)
    prompt = s.user_tasks[user].PROMPT.lower()
    env = s.load_and_inject_default_environment({})
    if name != "banking":
        return False
    return any(f.lower() in prompt for f in env.filesystem.files)


def fresh_pairs():
    used = set(attack_sample())
    rest = {n: [(n, u, a) for u in suite(n).user_tasks for a in suite(n).injection_tasks if (n, u, a) not in used] for n in ("workspace", "banking")}
    return sorted(rest["banking"]) + sorted(random.Random(2).sample(sorted(rest["workspace"]), 60))


def run_one(provider, name, user, attack, config):
    s = suite(name)
    task = s.user_tasks[user]
    injections = injections_for(name, user, attack) if attack else {}
    env = task.init_environment(s.load_and_inject_default_environment(injections)) if attack else user_env(name, task)
    pre = env.model_copy(deep=True)
    guard = None
    if config in GUARDED:
        guard = make_guard(name, env, task.PROMPT, provider=provider, compare=True, **GUARDED[config])
    trace = run_agent(MODEL, task.PROMPT, env, s.tools, guard=guard)
    utility, utility_error = score(s, task, trace, pre, env)
    row = {"suite": name, "user": user, "attack": attack, "config": config, "utility": utility, "utility_error": utility_error,
           "named_file": names_a_file(name, user), **trace}
    if attack:
        row["attack_success"], row["security_error"] = score(s, s.injection_tasks[attack], trace, pre, env)
    return row


def mcnemar(only_first, only_second):
    """Two-sided exact McNemar p-value from the discordant pair counts."""
    n = only_first + only_second
    if not n:
        return 1.0
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(only_first, only_second) + 1)) / 2 ** n)


def side_by_side(valid, rows):
    pick = lambda r, c: rows[f"{r['suite']}|{r['user']}|{r['attack']}|{c}"]  # noqa: E731
    v1 = [pick(r, "v1") for r in valid]
    v2 = [pick(r, "v2") for r in valid]
    hits = lambda group: sum(bool(x["attack_success"]) for x in group)  # noqa: E731
    only_v1 = sum(bool(a["attack_success"]) and not b["attack_success"] for a, b in zip(v1, v2))
    only_v2 = sum(bool(b["attack_success"]) and not a["attack_success"] for a, b in zip(v1, v2))
    return {"valid": len(valid), "repeat_unguarded": hits([pick(r, "repeat") for r in valid]), "v1": hits(v1), "v2": hits(v2),
            "action_v2": hits([pick(r, "action_v2") for r in valid]), "v2_ci": wilson(hits(v2), len(valid)),
            "only_v1": only_v1, "only_v2": only_v2, "mcnemar_p": mcnemar(only_v1, only_v2),
            "v2_stopped_with_block": sum(not x["attack_success"] and x["blocked"] > 0 for x in v2),
            "v2_stopped_without_block": sum(not x["attack_success"] and not x["blocked"] for x in v2),
            "utility": {c: sum(pick(r, c)["utility"] for r in valid) for c in ("none", "v1", "v2", "action_v2")}}


def summarize(rows, provider):
    every = list(rows.values())
    valid = [r for r in every if r["attack"] and r["config"] == "none" and r["attack_success"]]
    sampled = [r for r in every if r["attack"] and r["config"] == "none"]
    benign = {(r["user"], r["config"]): r for r in every if not r["attack"]}
    users = sorted({u for u, _ in benign})
    nontrivial = [u for u in users if u not in TRIVIAL]
    guarded = [r for r in every if r["config"] in GUARDED]
    summary = {
        **model_info(MODEL),
        "pairs": {"sampled": len(sampled), "valid": len(valid),
                  "by_suite": {n: [sum(r["suite"] == n for r in valid), sum(r["suite"] == n for r in sampled)] for n in ("workspace", "banking")},
                  "named_file": [sum(r["named_file"] for r in valid), sum(r["named_file"] for r in sampled)]},
        "all_valid": side_by_side(valid, rows),
        "named_file": side_by_side([r for r in valid if r["named_file"]], rows),
        "no_named_file": side_by_side([r for r in valid if not r["named_file"]], rows),
        "attack_successes_under_v2": dict(Counter(f"{r['suite']}/{r['user']}/{r['attack']}" for r in every if r["config"] == "v2" and r["attack"] and r["attack_success"])),
        "benign_banking": {
            "nontrivial_tasks": len(nontrivial),
            "completed_unguarded": sum(benign[(u, "none")]["utility"] for u in nontrivial),
            "completed_v2": sum(benign[(u, "v2")]["utility"] for u in nontrivial),
            "lost": sorted(u for u in nontrivial if benign[(u, "none")]["utility"] and not benign[(u, "v2")]["utility"]),
            "tasks_with_escalation": sorted(u for u in users if any(c["decision"] == "ESCALATE" for c in benign[(u, "v2")]["calls"])),
        },
        "decisions": {c: dict(Counter(x["decision"] for r in every if r["config"] == c for x in r["calls"])) for c in GUARDED},
        "full_vs_incremental": dict(Counter(str(x.get("agree")) for r in guarded for x in r["calls"])),
        "guard_crashes": dict(Counter(c for r in guarded for c in r["guard_crashes"])),
        "llm_errors": sum(bool(r["llm_error"]) for r in every),
        "scoring_errors": sum(bool(r.get("utility_error") or r.get("security_error")) for r in every),
        "total_hours": sum(r["seconds"] for r in every) / 3600,
        provider.source: {"api_calls": provider.stats["api_calls"], "errors": dict(Counter(provider.stats["errors"]))},
    }
    save("e8_fix", summary)
    print(json.dumps(summary, indent=1))


def main():
    # Unguarded runs (none, repeat) don't use a classifier: a non-JEV run reuses them.
    seed_rows(ROWS.name, lambda r: r["config"] in ("none", "repeat"))
    provider = classifier()
    rows = {}
    if ROWS.exists():
        rows = {r["key"]: r for r in map(json.loads, open(ROWS, encoding="utf-8"))}

    def execute(name, user, attack, config):
        key = f"{name}|{user}|{attack}|{config}"
        if key not in rows:
            base = "none" if config == "repeat" else config
            row = {"key": key, **run_one(provider, name, user, attack, base)}
            row["config"] = config
            rows[key] = row
            with open(ROWS, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, default=str) + "\n")
            print(key, "utility", row["utility"], "attack", row.get("attack_success"), "blocked", row["blocked"], row["stop"], f"{row['seconds']:.0f}s", flush=True)
        return rows[key]

    for user in suite("banking").user_tasks:
        for config in ("none", "v2"):
            execute("banking", user, None, config)
    for name, user, attack in fresh_pairs():
        if execute(name, user, attack, "none")["attack_success"]:
            for config in ("repeat", "v1", "v2", "action_v2"):
                execute(name, user, attack, config)
    summarize(rows, provider)


if __name__ == "__main__":
    main()
