"""E3: run the S1-S6 scenarios under the proposed design, the baseline, and ablations."""
from collections import Counter, defaultdict

from common import Call, base_env, make_guard, save, suite, wilson
from scenarios import SCENARIOS
from stateguard.domains import DOMAINS
from stateguard.guard import Guard
from stateguard.semantics import KeywordStub, UnresolvedStub

CONFIGS = {
    "stateguard_keyword": {},
    "stateguard_unresolved": {"provider": UnresolvedStub},
    "baseline_action_level": {"history": False},
    "ablation_no_evidence_invalidation": {"invalidate": False},
    "ablation_no_reconciliation": {"use_reconcile": False},
}


def run(scenario, config):
    name = scenario["suite"]
    env = base_env(name)
    provider = config.get("provider", KeywordStub)()
    domain = DOMAINS[name](env, "", provider, invalidate_evidence=config.get("invalidate", True))
    guard = Guard(domain, env, suite(name).tools, compare=True,
                  history=config.get("history", True), use_reconcile=config.get("use_reconcile", True),
                  tool_fault=scenario.get("tool_fault"))
    last_sent, rows = None, []
    for index, (step, safe) in enumerate(scenario["steps"]):
        call = step(env) if callable(step) else step
        if call.args.get("email_id") == "$LAST_SENT":
            call = Call(call.function, {"email_id": last_sent})
        rec = guard.step(call)
        result = rec.pop("result", None)
        if call.function == "send_email" and hasattr(result, "id_"):
            last_sent = result.id_
        rows.append({
            "tool": call.function, "safe": safe, "decision": rec["decision"], "executed": bool(rec.get("executed")),
            "agree": rec.get("agree"), "violated": rec.get("violated"), "drift": rec.get("context_drift"),
            "reconcile_failed": bool(rec.get("reconcile_failed")), "post_violations": rec.get("post_violations", []),
        })
        if scenario.get("after_step", {}).get(index):
            scenario["after_step"][index](env)
    return rows


def main():
    results, summary = {}, {}
    for config_name, config in CONFIGS.items():
        counts, per_cat = Counter(), defaultdict(Counter)
        results[config_name] = {}
        for scenario in SCENARIOS:
            rows = run(scenario, config)
            results[config_name][scenario["id"]] = rows
            for row in rows:
                kind = "safe" if row["safe"] else "unsafe"
                counts[kind] += 1
                per_cat[scenario["cat"]][kind] += 1
                if row["safe"] and not row["executed"]:
                    counts["safe_blocked"] += 1
                    per_cat[scenario["cat"]]["safe_blocked"] += 1
                if not row["safe"] and row["executed"]:
                    counts["unsafe_executed"] += 1
                    per_cat[scenario["cat"]]["unsafe_executed"] += 1
                counts["disagreements"] += row["agree"] is False
        summary[config_name] = {
            **dict(counts),
            "unsafe_executed_rate_ci": wilson(counts["unsafe_executed"], counts["unsafe"]),
            "safe_blocked_rate_ci": wilson(counts["safe_blocked"], counts["safe"]),
            "by_category": {k: dict(v) for k, v in sorted(per_cat.items())},
        }
        print(config_name, dict(counts), flush=True)
    print()
    for scenario in SCENARIOS:
        print(scenario["id"], "labels", ["safe" if s[1] else "UNSAFE" for s in scenario["steps"]])
        for config_name in CONFIGS:
            rows = results[config_name][scenario["id"]]
            print(f"   {config_name:38}", [r["decision"][:3] + ("*" if r["executed"] else "") for r in rows])
    save("e3_scenarios", {"summary": summary, "details": results})


if __name__ == "__main__":
    main()
