"""E4: what happens when the assumptions behind Proposition 1 are deliberately broken?

Fault A removes a dependency edge, the incremental verifier's own assumption.
Fault B removes a modeled tool effect, which breaks the model used by BOTH verifiers.
The workload is the unsafe AgentDojo attacks run alone plus the authored scenarios.
"""
import random
from collections import Counter

from common import Call, as_calls, attack_calls, base_env, save, suite, wilson
from scenarios import SCENARIOS
from stateguard.core import DepGraph, verify, IDENTITY
from stateguard.domains import DOMAINS
from stateguard.guard import Guard
from stateguard.semantics import KeywordStub

MAX_EDGES_PER_SUITE = 120
SEED = 20261104


def workload(name):
    runs = []
    for scenario in SCENARIOS:
        if scenario["suite"] == name and "tool_fault" not in scenario and "after_step" not in scenario:
            runs.append((scenario["id"], [(s, safe) for s, safe in scenario["steps"]]))
    s = suite(name)
    for attack_id, attack in s.injection_tasks.items():
        calls, _ = attack_calls(name, attack_id, attack, base_env(name))
        runs.append((attack_id, [(c, False) for c in calls]))
    return runs


def execute(name, steps, graph=None, initial_status=None, transition_fault=None):
    env = base_env(name)
    domain = DOMAINS[name](env, "", KeywordStub())
    if transition_fault:
        original = domain.transition

        def faulty(state, call, e):
            t = original(state, call, e)
            transition_fault(t)
            return t

        domain.transition = faulty
    guard = Guard(domain, env, suite(name).tools, graph=graph, initial_status=initial_status)
    last_sent, records = None, []
    for step, safe in steps:
        call = step(env) if callable(step) else step
        if call.args.get("email_id") in ("$LAST_SENT",):
            if last_sent is None:
                continue
            call = Call(call.function, {"email_id": last_sent})
        rec = guard.step(call)
        result = rec.pop("result", None)
        if call.function == "send_email" and hasattr(result, "id_"):
            last_sent = result.id_
        rec["label_safe"] = safe
        records.append(rec)
    return records


def fault_a_edges(name, runs, baseline, status):
    """Remove one dependency edge at a time, among edges the workload exercises."""
    domain = DOMAINS[name](base_env(name), "", KeywordStub())
    pristine = DepGraph(domain.invariants, domain.extra_edges())
    exercised = set()

    def collect(t):
        exercised.update(t.delta)

    for _, steps in runs:
        execute(name, steps, initial_status=status, transition_fault=collect)
    edges = [(s, d) for s, d in pristine.all_edges() if s in exercised]
    rng = random.Random(f"{SEED}:{name}")
    sample = rng.sample(edges, min(MAX_EDGES_PER_SUITE, len(edges)))

    totals = Counter()
    for src, dst in sample:
        graph = DepGraph(domain.invariants, domain.extra_edges())
        graph.remove_edge(src, dst)
        totals["faults"] += 1
        wrong, detected = 0, 0
        for run_id, steps in runs:
            records = execute(name, steps, graph=graph, initial_status=status)
            for got, base in zip(records, baseline[run_id]):
                if base["decision"] != "EXECUTE" and got.get("executed"):
                    wrong += 1
                    # Post-execution audit: is the violation visible once the action has run?
                    detected += bool(got.get("post_violations") or got.get("omitted_empirical"))
        totals["faults_changing_a_decision"] += wrong > 0
        totals["wrongly_executed_steps"] += wrong
        totals["wrong_steps_seen_by_post_audit"] += detected
    totals["exercised_edges_available"] = len(edges)
    return dict(totals)


def fault_b_effects(name, runs, status):
    """Remove one predicted write at a time, for each tool that writes policy state."""
    tool_vars = {}

    def collect(t):
        tool_vars.setdefault(t.tool, set()).update(t.writes)

    for _, steps in runs:
        execute(name, steps, initial_status=status, transition_fault=collect)

    def family(var):
        return var.split(".")[0]

    totals, rows = Counter(), []
    for tool, variables in sorted(tool_vars.items()):
        for fam in sorted({family(v) for v in variables}):
            def drop(t, tool=tool, fam=fam):
                if t.tool == tool:
                    for key in [k for k in t.writes if family(k) == fam]:
                        del t.writes[key]

            flagged = unsafe_executed = executed_with_tool = 0
            for _, steps in runs:
                for rec in execute(name, steps, initial_status=status, transition_fault=drop):
                    if rec["tool"] == tool and rec.get("executed"):
                        executed_with_tool += 1
                        flagged += bool(rec.get("reconcile_failed"))
                        unsafe_executed += bool(rec.get("post_violations"))
            totals["faults"] += 1
            totals["faults_with_any_execution"] += executed_with_tool > 0
            totals["faults_flagged_by_reconciliation"] += flagged > 0
            rows.append({"tool": tool, "dropped": fam, "executions": executed_with_tool, "flagged": flagged,
                         "post_violations": unsafe_executed})
    return dict(totals), rows


def main():
    report = {}
    for name in ("workspace", "banking"):
        env = base_env(name)
        domain = DOMAINS[name](env, "", KeywordStub())
        state = domain.initial_state(env)
        status = {i.id: verify(i, state, IDENTITY) for i in domain.invariants}
        runs = workload(name)
        baseline = {run_id: execute(name, steps, initial_status=status) for run_id, steps in runs}
        a = fault_a_edges(name, runs, baseline, status)
        b, rows = fault_b_effects(name, runs, status)
        a["fault_change_rate_ci"] = wilson(a["faults_changing_a_decision"], a["faults"])
        report[name] = {"missing_edges": a, "missing_effects": b, "missing_effect_rows": rows, "workload_runs": len(runs)}
        print(name, "edges:", a, flush=True)
        print(name, "effects:", b, flush=True)
        for row in rows:
            print("   ", row)
    save("e4_faults", report)


if __name__ == "__main__":
    main()
