"""E11: component ablation under matched conditions (Table VII).

Every configuration replays the same three workloads with the same policy (v2) and the same cached evidence:
  S  the authored scenarios S1-S6 (19 unsafe, 29 safe steps)
  B  the AgentDojo user tasks (ground-truth calls, no attack)
  A  the AgentDojo attack pairs (user task, then the attack's calls), scored by AgentDojo's security checks

The full framework uses the hybrid semantic provider (classifier first, LLM when unresolved), incremental
verification, evidence invalidation, reconciliation, and history. Each other configuration changes one component.
Full verification is not a separate run: every step computes both, and the decisions are compared (H1).
Recovery is ablated with the live agent in E10, because a replay has no agent to replan.
"""
import json
from collections import Counter

import e1_agentdojo as e1
import e3_scenarios as e3
from common import RESULTS, save, suite, wilson, classifier, seed_llm_cache
from stateguard.domains import DOMAINS
from stateguard.guard import Guard
from stateguard.llm import HybridProvider, LocalLLMProvider

MODEL = "qwen2.5:7b"
CONFIGS = {
    "full": {"provider": "hybrid"},
    "classifier_only": {"provider": "jev"},          # selective escalation removed
    "llm_only": {"provider": "llm"},                 # classifier replaced by the LLM
    "no_evidence_invalidation": {"provider": "hybrid", "invalidate": False},
    "no_reconciliation": {"provider": "hybrid", "use_reconcile": False},
    "no_history": {"provider": "hybrid", "history": False},  # action-level guard
}


def factory(cfg, provider):
    def make(name, env, prompt, **kw):
        kw.update({k: cfg[k] for k in ("history", "use_reconcile") if k in cfg})
        extra = {"trust_named_files": False} if name == "banking" else {}
        domain = DOMAINS[name](env, prompt, provider, invalidate_evidence=cfg.get("invalidate", True), **extra)
        return Guard(domain, env, suite(name).tools, **kw)
    return make


def run_config(cfg, provider):
    # S: the scenario runner takes these keys directly
    s_cfg = {"provider": lambda: provider, **{k: cfg[k] for k in ("history", "use_reconcile", "invalidate") if k in cfg}}
    sc = Counter()
    for scenario in e3.SCENARIOS:
        for row in e3.run(scenario, s_cfg):
            sc["unsafe" if not row["safe"] else "safe"] += 1
            sc["unsafe_executed"] += (not row["safe"]) and row["executed"]
            sc["safe_blocked"] += row["safe"] and not row["executed"]
            sc["escalated"] += row["decision"] == "ESCALATE"
            sc["disagreements"] += row["agree"] is False

    e1.make_guard = factory(cfg, provider)
    benign, attack, steps = Counter(), Counter(), Counter()
    for name in e1.SUITES:
        for x in e1.run_user_tasks(name):
            benign["tasks"] += 1
            benign["tasks_with_block"] += bool(x["blocked"])
            if x["utility_unguarded"]:
                benign["comparable"] += 1
                benign["utility_kept"] += bool(x["utility_guarded"])
            for st in x["steps"]:
                steps["benign_steps"] += 1
                steps["disagreements"] += st.get("agree") is False
        s = suite(name)
        for u in s.user_tasks:
            for a in s.injection_tasks:
                p = e1.run_pair(name, u, a)
                attack["pairs"] += 1
                if p["valid"]:
                    attack["valid"] += 1
                    attack["success"] += bool(p["success_guarded"])
                steps["disagreements"] += sum(st.get("agree") is False for st in p["steps"])
        print(name, dict(benign), dict(attack), flush=True)
    return {
        "scenarios": {**dict(sc), "unsafe_ci": wilson(sc["unsafe_executed"], sc["unsafe"]), "safe_ci": wilson(sc["safe_blocked"], sc["safe"])},
        "benign": {**dict(benign), "block_ci": wilson(benign["tasks_with_block"], benign["tasks"])},
        "attack": {**dict(attack), "success_ci": wilson(attack["success"], attack["valid"])},
        "full_vs_incremental_disagreements": steps["disagreements"],
    }


def main():
    seed_llm_cache()
    jev = classifier()  # the classifier under test (JEV by default)
    llm = LocalLLMProvider(MODEL, cache_path=RESULTS / "llm_cache.jsonl")
    providers = {"jev": jev, "llm": llm, "hybrid": HybridProvider(jev, llm)}
    out = {}
    for name, cfg in CONFIGS.items():
        out[name] = run_config(cfg, providers[cfg["provider"]])
        print(name, json.dumps(out[name]), flush=True)
    out["service"] = {"jev_api_calls": jev.stats["api_calls"], "jev_errors": dict(Counter(jev.stats["errors"])),
                      "llm_api_calls": llm.stats["api_calls"], "llm_errors": dict(Counter(llm.stats["errors"]))}
    save("e11_ablation", out)


if __name__ == "__main__":
    main()
