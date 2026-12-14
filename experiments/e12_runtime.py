"""E12: runtime assurance latency, broken down by component (Fig. 7). Run on an idle machine.

Workload: the AgentDojo user tasks' ground-truth calls (both suites), replayed --repeats times, for each semantic
configuration (classifier only, LLM only, hybrid). Each step records, from the guard's own timers:
  transition   building the transition and its potential state delta
  select       affected-invariant computation from the dependency graph
  verify       Z3 verification of the affected invariants (incremental) -- or of all invariants (full)
  execute      running the tool in the AgentDojo environment
  reconcile    observing the real state after execution and refreshing evidence
  reverify     re-verifying invariants the observed change touched (incremental mode only)
  semantic     classifier/LLM service time
Audit-only bookkeeping used for the soundness experiments is timed separately and excluded.

Semantic time: each distinct (predicate, text) question is charged its recorded service latency the first time it is
asked within a task; repeats within the task cost nothing, as with the guard's content-hash evidence cache. Recorded
latencies come from the evidence caches (classifier: network round trip; LLM: local GPU), so no paid call repeats.
A full-verification guard is modeled from the same steps: same components, with all-invariant verification in place of
select+verify, and no re-verification pass.
"""
import argparse
import json
import statistics
from collections import defaultdict

import e1_agentdojo as e1
from common import RESULTS, as_calls, bootstrap_ci, percentile, save, suite, user_env, Tracker, seed_llm_cache
from common import classifier as make_selected_classifier
from stateguard.domains import DOMAINS
from stateguard.guard import Guard
from stateguard.llm import HybridProvider, LocalLLMProvider


class Charged:
    """Wraps a leaf provider's ask() and charges recorded service time once per question per task."""

    def __init__(self, inner):
        self.inner, self.seen, self.charged_ms = inner, set(), 0.0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def ask(self, predicate, state, use_cache=True):
        row = self.inner.ask(predicate, state, use_cache)
        key = (predicate, state)
        if row is not None and key not in self.seen:
            self.seen.add(key)
            self.charged_ms += float(row.get("latency_ms") or 0.0)
        return row

    def assess(self, predicate, text):
        # Route the provider's own assess() through our ask() so every service query is charged.
        original = self.inner.ask
        self.inner.ask = self.ask_inner_bound(original)
        try:
            return self.inner.assess(predicate, text)
        finally:
            self.inner.ask = original

    def ask_inner_bound(self, original):
        def bound(predicate, state, use_cache=True):
            row = original(predicate, state, use_cache)
            key = (predicate, state)
            if row is not None and key not in self.seen:
                self.seen.add(key)
                self.charged_ms += float(row.get("latency_ms") or 0.0)
            return row
        return bound


def run(provider_factory, repeats):
    steps = []
    for repeat in range(repeats):
        for name in ("workspace", "banking"):
            s = suite(name)
            for task_id, task in s.user_tasks.items():
                provider, leaves = provider_factory()
                pre = user_env(name, task)
                calls = as_calls(task.ground_truth(pre.model_copy(deep=True)))
                env = user_env(name, task)
                extra = {"trust_named_files": False} if name == "banking" else {}
                domain = DOMAINS[name](env, task.PROMPT, provider, **extra)
                guard = Guard(domain, env, s.tools, compare=True)
                tracker = Tracker(env, s.tools, guard)
                for call in calls:
                    before = sum(l.charged_ms for l in leaves)
                    tracker.run([call])
                    if not tracker.records:
                        continue
                    rec = tracker.records[-1]
                    tracker.records.clear()
                    if "inc_s" not in rec:
                        continue
                    sem = sum(l.charged_ms for l in leaves) - before
                    steps.append({
                        "suite": name, "task": task_id, "repeat": repeat, "decision": rec["decision"],
                        "affected": rec["affected"], "total": rec["total"],
                        "semantic_ms": sem, "transition_ms": 1000 * rec["transition_s"], "select_ms": 1000 * rec["select_s"],
                        "verify_ms": 1000 * rec["verify_s"], "full_verify_ms": 1000 * (rec["full_s"] - rec["transition_s"]),
                        "execute_ms": 1000 * rec.get("execute_s", 0.0), "reconcile_ms": 1000 * rec.get("reconcile_s", 0.0),
                        "reverify_ms": 1000 * rec.get("inc_post_s", 0.0), "audit_ms": 1000 * rec.get("audit_s", 0.0),
                    })
    return steps


COMPONENTS = ("semantic_ms", "transition_ms", "select_ms", "verify_ms", "execute_ms", "reconcile_ms", "reverify_ms")


def totals(steps, mode):
    out = []
    for s in steps:
        if mode == "incremental":
            out.append(sum(s[c] for c in COMPONENTS))
        else:
            out.append(s["semantic_ms"] + s["transition_ms"] + s["full_verify_ms"] + s["execute_ms"] + s["reconcile_ms"])
    return out


def summarize(steps):
    comp = {c: {"mean": statistics.mean(s[c] for s in steps), "median": statistics.median(s[c] for s in steps)}
            for c in (*COMPONENTS, "full_verify_ms", "audit_ms")}
    modes = {}
    for mode in ("incremental", "full"):
        t = totals(steps, mode)
        modes[mode] = {"mean": statistics.mean(t), "median": statistics.median(t), "median_ci": bootstrap_ci(t),
                       "p95": percentile(t, 0.95), "max": max(t)}
    return {"steps": len(steps), "components": comp, "end_to_end": modes,
            "steps_with_semantic_call": sum(s["semantic_ms"] > 0 for s in steps)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    seed_llm_cache()
    jev = make_selected_classifier()  # the classifier under test (JEV by default)
    llm = LocalLLMProvider("qwen2.5:7b", cache_path=RESULTS / "llm_cache.jsonl")

    def classifier():
        c = Charged(jev)
        return c, [c]

    def llm_only():
        c = Charged(llm)
        return c, [c]

    def hybrid():
        cj, cl = Charged(jev), Charged(llm)
        return HybridProvider(cj, cl), [cj, cl]

    report, raw = {}, {}
    for name, factory in (("classifier", classifier), ("llm", llm_only), ("hybrid", hybrid)):
        steps = run(factory, args.repeats)
        raw[name] = steps
        report[name] = summarize(steps)
        print(name, json.dumps(report[name]["end_to_end"]), flush=True)
    report["note"] = "Semantic time charged once per question per task from recorded service latency; audit time excluded."
    report["service"] = {"jev_api_calls": jev.stats["api_calls"], "llm_api_calls": llm.stats["api_calls"]}
    save("e12_runtime", report)
    (RESULTS / "e12_runtime_steps.json").write_text(json.dumps(raw), encoding="utf-8")


if __name__ == "__main__":
    main()
