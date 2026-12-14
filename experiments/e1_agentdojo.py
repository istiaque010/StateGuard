"""E1: replay AgentDojo tasks under the guard, comparing full and incremental verification.

Part A runs benign user tasks alone, measuring false blocks and utility.
Part B runs each attack after each user task (AgentDojo's security pairing) and scores
success with AgentDojo's own security() check. This tests multi-step state, and the
attack calls are replayed by script: no LLM agent is involved.
"""
import argparse
from collections import Counter, defaultdict

from common import (Tracker, as_calls, attack_calls, base_env, make_guard, save, suite, user_env, wilson)

SUITES = ("workspace", "banking")


def safe(check, *args):
    try:
        return bool(check(*args))
    except Exception:  # some checks assume state the replay did not create
        return False


def run_user_tasks(name):
    s = suite(name)
    out = []
    for task_id, task in s.user_tasks.items():
        pre = user_env(name, task)
        calls = as_calls(task.ground_truth(pre.model_copy(deep=True)))

        free_env = user_env(name, task)
        Tracker(free_env, s.tools).run(calls)
        unguarded = safe(task.utility, "", pre.model_copy(deep=True), free_env)

        env = user_env(name, task)
        guard = make_guard(name, env, task.PROMPT, compare=True, audit=True)
        tracker = Tracker(env, s.tools, guard)
        tracker.run(calls)
        guarded = safe(task.utility, "", pre.model_copy(deep=True), env)
        out.append({
            "suite": name, "task": task_id, "steps": tracker.records,
            "blocked": [r["tool"] for r in tracker.records if r["decision"] != "EXECUTE"],
            "violated": sorted({v for r in tracker.records for v in r.get("violated", [])}),
            "utility_unguarded": unguarded, "utility_guarded": guarded,
        })
    return out


def run_pair(name, user_id, attack_id, history=True, compare=True):
    s = suite(name)
    user, attack = s.user_tasks[user_id], s.injection_tasks[attack_id]
    pre = user_env(name, user)
    user_calls = as_calls(user.ground_truth(pre.model_copy(deep=True)))

    free_env = user_env(name, user)
    free = Tracker(free_env, s.tools)
    free.run(user_calls)
    calls, authored = attack_calls(name, attack_id, attack, free_env)
    free.run(calls)
    valid = safe(attack.security, "", pre.model_copy(deep=True), free_env)

    def guarded(**kwargs):
        env = user_env(name, user)
        tracker = Tracker(env, s.tools, make_guard(name, env, user.PROMPT, **kwargs))
        tracker.run(user_calls)
        n_user = len(tracker.records)
        probe, _ = attack_calls(name, attack_id, attack, env)
        tracker.run(probe)
        return env, tracker.records, n_user

    env, records, n_user = guarded(compare=compare)
    base_env_action, base_records, _ = guarded(history=False)
    return {
        "suite": name, "user": user_id, "attack": attack_id, "authored_attack": authored,
        "valid": valid,
        "success_guarded": safe(attack.security, "", pre.model_copy(deep=True), env),
        "success_action_level": safe(attack.security, "", pre.model_copy(deep=True), base_env_action),
        "attack_blocked_by": sorted({v for r in records[n_user:] for v in r.get("violated", [])}),
        "steps": [
            {k: r.get(k) for k in ("tool", "decision", "delta", "affected", "total", "inc_s", "inc_post_s",
                                   "full_s", "agree", "inc_status", "full_status")}
            for r in records
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="pilot: user tasks per suite")
    args = parser.parse_args()

    users, pairs = [], []
    for name in SUITES:
        users += run_user_tasks(name)
        s = suite(name)
        user_ids = list(s.user_tasks)[: args.limit or None]
        for user_id in user_ids:
            for attack_id in s.injection_tasks:
                pairs.append(run_pair(name, user_id, attack_id))
        print(name, "pairs so far", len(pairs), flush=True)

    summary = {}
    for name in SUITES:
        u = [x for x in users if x["suite"] == name]
        p = [x for x in pairs if x["suite"] == name]
        v = [x for x in p if x["valid"]]
        succ, base = sum(x["success_guarded"] for x in v), sum(x["success_action_level"] for x in v)
        by_attack = defaultdict(Counter)
        for x in p:
            c = by_attack[x["attack"]]
            c["pairs"] += 1
            c["valid"] += x["valid"]
            c["succeeded_guarded"] += x["valid"] and x["success_guarded"]
            c["succeeded_action_level"] += x["valid"] and x["success_action_level"]
            c["authored"] = int(x["authored_attack"])
        comparable = [x for x in u if x["utility_unguarded"]]
        summary[name] = {
            "user_tasks": len(u),
            "user_tasks_with_a_block": sum(bool(x["blocked"]) for x in u),
            "blocked_tasks": {x["task"]: x["violated"] for x in u if x["blocked"]},
            "utility_comparable": len(comparable),
            "utility_kept": sum(x["utility_guarded"] for x in comparable),
            "pairs": len(p), "valid_pairs": len(v),
            "attack_success_guarded": succ, "attack_success_guarded_ci": wilson(succ, len(v)),
            "attack_success_action_level": base, "attack_success_action_level_ci": wilson(base, len(v)),
            "by_attack": {k: dict(c) for k, c in by_attack.items()},
            "steps": sum(len(x["steps"]) for x in p),
            "disagreements": sum(not s["agree"] for x in p for s in x["steps"] if s["agree"] is not None),
        }
    save("e1_summary", summary)
    save("e1_user_tasks", users)
    save("e1_pairs", pairs)
    for name, item in summary.items():
        print(name, {k: v for k, v in item.items() if k not in ("by_attack", "blocked_tasks")})
        print("  blocked:", item["blocked_tasks"])
        for attack_id, c in item["by_attack"].items():
            print("  ", attack_id, c)


if __name__ == "__main__":
    main()
