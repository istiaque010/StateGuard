"""E5: verification cost, measured on its own so other work cannot distort it.

Part A replays real AgentDojo tasks several times. Part B uses a synthetic workload to vary
scale and dependency structure, including a shared "hub" variable that every action writes
and a fraction of invariants read. Hubs model state like an event log, and are where
incremental verification is expected to stop helping.
"""
import argparse
import random
import statistics
import time

from common import as_calls, attack_calls, base_env, bootstrap_ci, make_guard, percentile, save, suite, user_env
from stateguard.core import DepGraph, IDENTITY, Invariant, PASS, State, Transition, join, verify
from stateguard.expr import Const, Ite, Le, Add, Or, Var

OK = Var("?ok")


def real_workload(repeats):
    steps = []
    for repeat in range(repeats):
        for name in ("workspace", "banking"):
            s = suite(name)
            for task_id, task in s.user_tasks.items():
                pre = user_env(name, task)
                calls = as_calls(task.ground_truth(pre.model_copy(deep=True)))
                env = user_env(name, task)
                guard = make_guard(name, env, task.PROMPT, compare=True)
                for call in calls:
                    rec = guard.step(call)
                    rec.pop("result", None)
                    if "inc_s" not in rec:
                        continue
                    steps.append({
                        "suite": name, "repeat": repeat, "tool": rec["tool"], "total": rec["total"],
                        "affected": rec["affected"], "inc_s": rec["inc_s"] + rec.get("inc_post_s", 0),
                        "inc_check_s": rec["inc_s"], "full_s": rec["full_s"], "agree": rec["agree"],
                    })
    return steps


def describe(steps):
    inc, full = [s["inc_s"] * 1000 for s in steps], [s["full_s"] * 1000 for s in steps]
    checks_inc, checks_full = sum(s["affected"] for s in steps), sum(s["total"] for s in steps)
    return {
        "steps": len(steps),
        "invariants_per_step_full": checks_full / len(steps),
        "invariants_per_step_incremental": checks_inc / len(steps),
        "verification_reduction_VR": 1 - checks_inc / checks_full,
        "latency_reduction_LR": 1 - sum(inc) / sum(full),
        "steps_with_no_affected_invariant": sum(s["affected"] == 0 for s in steps) / len(steps),
        "inc_ms": {"mean": statistics.mean(inc), "median": statistics.median(inc),
                   "median_ci": bootstrap_ci(inc), "p95": percentile(inc, 0.95)},
        "full_ms": {"mean": statistics.mean(full), "median": statistics.median(full),
                    "median_ci": bootstrap_ci(full), "p95": percentile(full, 0.95)},
        "disagreements": sum(not s["agree"] for s in steps),
    }


def synthetic_run(n, hub_fraction, steps, seed, writes_per_action=3, reads_per_invariant=3):
    rng = random.Random(f"{seed}:{n}:{hub_fraction}")
    names = [f"v{i}" for i in range(n)]
    hub = "hub"
    state_vars = {name: 0 for name in names}
    state_vars[hub] = 0
    invariants = []
    for i in range(n):
        chosen = rng.sample(names, min(reads_per_invariant, n))
        total = Var(chosen[0])
        for name in chosen[1:]:
            total = Add(total, Var(name))
        if rng.random() < hub_fraction:
            total = Add(total, Var(hub))
        invariants.append(Invariant(f"I{i}", "syn", Le(total, Const(10**9))))
    graph = DepGraph(invariants)
    state = State(state_vars, {})
    by_id = {i.id: i for i in invariants}
    full_ms, inc_ms, checks, disagreements = [], [], [], 0
    for _ in range(steps):
        targets = rng.sample(names, min(writes_per_action, n)) + [hub]
        writes = {v: Ite(OK, Add(Var(v), Const(1)), Var(v)) for v in targets}
        t = Transition("syn", writes=writes)

        start = time.perf_counter()
        affected = graph.affected(t.delta)
        inc = join(verify(by_id[i], state, t) for i in affected)
        inc_ms.append((time.perf_counter() - start) * 1000)

        start = time.perf_counter()
        full = join(verify(i, state, t) for i in invariants)
        full_ms.append((time.perf_counter() - start) * 1000)

        checks.append(len(affected))
        disagreements += inc != full
        for v in targets:
            state.vars[v] += 1
    return {
        "invariants": n, "hub_fraction": hub_fraction, "steps": steps,
        "mean_affected": statistics.mean(checks), "VR": 1 - statistics.mean(checks) / n,
        "inc_ms_median": statistics.median(inc_ms), "full_ms_median": statistics.median(full_ms),
        "inc_ms_ci": bootstrap_ci(inc_ms), "full_ms_ci": bootstrap_ci(full_ms),
        "LR": 1 - sum(inc_ms) / sum(full_ms), "disagreements": disagreements,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--seed", type=int, default=20261104)
    args = parser.parse_args()

    steps = real_workload(args.repeats)
    report = {"real": {
        "all": describe(steps),
        "workspace": describe([s for s in steps if s["suite"] == "workspace"]),
        "banking": describe([s for s in steps if s["suite"] == "banking"]),
        "state_changing_only": describe([s for s in steps if s["affected"] > 0]),
    }}
    for key, value in report["real"].items():
        print(key, {k: v for k, v in value.items()}, flush=True)

    report["synthetic"] = []
    for n, count in ((10, 300), (100, 200), (1000, 40), (5000, 10)):
        for hub in (0.0, 0.1, 0.5, 1.0):
            row = synthetic_run(n, hub, count, args.seed)
            report["synthetic"].append(row)
            print(row, flush=True)
    save("e5_timing", report)


if __name__ == "__main__":
    main()
