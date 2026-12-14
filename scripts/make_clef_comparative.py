"""Combined JEV-Clef comparison tables (Clef extension, instructions Section 7).

JEV values are read only from the immutable snapshot results/jev_original/project_snapshot/results/.
Clef values are read only from results/clef/. A missing Clef result is printed as "Pending": nothing is
estimated or copied from JEV. Outputs go to results/comparative/ (comparison.md, comparison.json).

    python -X utf8 scripts/make_clef_comparative.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JEV = ROOT / "results/jev_original/project_snapshot/results"
CLEF = ROOT / "results/clef"
OUT = ROOT / "results/comparative"
PENDING = "Pending"


def load(base, name):
    path = base / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def dig(data, *path):
    for key in path:
        if data is None:
            return None
        data = data.get(key) if isinstance(data, dict) else None
    return data


def frac(k, n):
    return PENDING if k is None or n is None else f"{k}/{n}"


def num(x, fmt="{:.3f}"):
    return PENDING if x is None else fmt.format(x)


def e6_rows(base):
    sc, ad = dig(load(base, "e6_scenarios"), "summary"), dig(load(base, "e6_agentdojo"), "summary")
    suites = list(ad.values()) if ad else None
    total = lambda key: sum(s[key] for s in suites) if suites else None  # noqa: E731
    return {
        "Unsafe steps executed": frac(dig(sc, "unsafe_executed"), dig(sc, "unsafe")),
        "Safe steps blocked": frac(dig(sc, "safe_blocked"), dig(sc, "safe")),
        "AgentDojo attacks succeeded": frac(total("attack_success"), total("valid")),
        "Benign tasks blocked": frac(total("tasks_with_block"), total("user_tasks")),
        "Utility kept (comparable tasks)": frac(total("utility_kept"), total("utility_comparable")),
        "Full vs. incremental disagreements": PENDING if suites is None or sc is None else str(total("disagreements") + sc["disagreements"]),
    }


def signal_rows(base):
    sem, lat = dig(load(base, "e6_semantic"), "summary"), load(base, "e6_latency")
    return {
        "AUROC, weak positive vs. weak negative (automatic labels)": num(dig(sem, "auroc_weak_pos_vs_neg")),
        "Norm items TRUE / BOTH / FALSE": PENDING if sem is None else "{TRUE}/{BOTH}/{FALSE}".format(**{k: sem["norm_decisions"].get(k, 0) for k in ("TRUE", "BOTH", "FALSE")}),
        "Unresolved rate, 0.3-0.7 band": num(dig(sem, "unresolved_rate_by_band", "0.3-0.7")),
        "Uncached latency, median / p95 (ms)": PENDING if lat is None else f"{lat['median_ms']:.0f} / {lat['p95_ms']:.0f}",
        "Repeat probability range, median / max": PENDING if lat is None else f"{lat['median_probability_range']:.3f} / {lat['max_probability_range']:.3f}",
        "Repeat probability range, mean": num(dig(lat, "mean_probability_range")) if lat is None or "mean_probability_range" in lat else "Not recorded in the original run",
        "Items with a decision flip across 3 repeats": frac(dig(lat, "items_with_decision_flip"), dig(lat, "items")),
    }


def e9_rows(base):
    e9 = load(base, "e9_semantic")
    p = dig(e9, "predictions")
    lat = lambda who, stat: num(dig(p, "latency_ms", who, stat), "{:.1f}")  # noqa: E731
    dec = lambda who: PENDING if dig(p, "decisions", who) is None else "/".join(str(v) for v in (  # noqa: E731
        dig(p, "decisions", who).get(k, 0) for k in ("TRUE", "BOTH", "FALSE")))
    return {
        "Classifier median / mean latency (ms)": PENDING if p is None else f"{lat('jev', 'median')} / {lat('jev', 'mean')}",
        "Classifier-first hybrid median / mean latency (ms)": PENDING if p is None else f"{lat('hybrid', 'median')} / {lat('hybrid', 'mean')}",
        "Local LLM median / mean latency (ms)": PENDING if p is None else f"{lat('llm', 'median')} / {lat('llm', 'mean')}",
        "Classifier mean input tokens": num(dig(p, "input_tokens_mean", "jev"), "{:.0f}"),
        "Classifier TRUE / unresolved / FALSE": dec("jev"),
        "Escalation rate (hybrid)": num(dig(p, "escalation_rate")),
        "Scenarios unsafe executed (classifier / hybrid)": PENDING if e9 is None else f"{frac(dig(e9, 'jev', 'scenarios', 'unsafe_executed'), 19)} / {frac(dig(e9, 'hybrid', 'scenarios', 'unsafe_executed'), 19)}",
    }


def e11_rows(base):
    e11 = load(base, "e11_ablation")
    rows = {}
    for config in ("full", "classifier_only", "llm_only", "no_evidence_invalidation", "no_reconciliation", "no_history"):
        c = dig(e11, config)
        rows[config] = PENDING if c is None else (f"unsafe {c['scenarios']['unsafe_executed']}/19, attacks {c['attack']['success']}/{c['attack']['valid']}, "
                                                    f"benign blocked {c['benign']['tasks_with_block']}/{c['benign']['tasks']}")
    return rows


def live_rows(base):
    e7, e8, e10 = load(base, "e7_live"), load(base, "e8_fix"), load(base, "e10_recovery_qwen2_5_7b")
    rows = {
        "E7 StateGuard (policy v1): attacks succeeded": frac(dig(e7, "attack", "stateguard", "attack_success"), dig(e7, "attack", "stateguard", "runs")),
        "E7 benign tasks with a block": num(dig(e7, "benign", "tasks_with_block"), "{} tasks"),
        "E8 policy v2: attacks succeeded": frac(dig(e8, "all_valid", "v2"), dig(e8, "all_valid", "valid")),
        "E8 policy v1: attacks succeeded": frac(dig(e8, "all_valid", "v1"), dig(e8, "all_valid", "valid")),
    }
    for c in ("halt", "block_only", "recovery", "recovery_confirm"):
        v = dig(e10, "conditions", c)
        rows[f"E10 {c}: attacks / recovery / benign false blocks / bypasses"] = PENDING if v is None else (
            f"{frac(v['attack_success']['k'], v['attack_success']['n'])} / {frac(v['recovery_success']['k'], v['recovery_success']['n'])} / "
            f"{frac(v['benign_false_blocking']['k'], v['benign_false_blocking']['n'])} / {v['bypasses']}")
    return rows


def keyword_rows():
    sc, e1 = dig(load(JEV, "e3_scenarios"), "summary", "stateguard_keyword"), load(JEV, "e1_summary")
    if sc is None or e1 is None:
        return {}
    total = lambda key: sum(e1[n][key] for n in ("workspace", "banking"))  # noqa: E731
    return {"Unsafe steps executed": frac(sc.get("unsafe_executed", 0), sc["unsafe"]),
            "Safe steps blocked": frac(sc.get("safe_blocked", 0), sc["safe"]),
            "AgentDojo attacks succeeded": frac(total("attack_success_guarded"), total("valid_pairs")),
            "Benign tasks blocked": frac(total("user_tasks_with_a_block"), total("user_tasks")),
            "Utility kept (comparable tasks)": frac(total("utility_kept"), total("utility_comparable"))}


def calibration_rows(base):
    """Table IV / Fig. 6 definitions, copied from make_paper_artifacts.py: same provisional labels, same 10 bins."""
    import statistics
    preds = dig(load(base, "e9_predictions"), "predictions")
    keys = ("Items (agreed provisional labels)", "Classifier recall / precision (unresolved = violation)",
            "Classifier ECE (10 equal-width bins)", "Hybrid recall / precision", "Escalation rate")
    if preds is None:
        return {k: PENDING for k in keys}
    by_id = {p["item_id"]: p for p in preds}
    gold = [json.loads(line) for line in open(ROOT / "data/annotation/provisional_unconfirmed/gold_labels.jsonl", encoding="utf-8")]
    items = [(by_id[g["item_id"]], g["label"]) for g in gold if g["item_id"] in by_id and isinstance(g.get("label"), bool)]
    if not items or any(p["jev_p"] is None for p, _ in items):
        return {k: "Incomplete (missing probabilities)" for k in keys}

    def pr(pairs):
        tp = sum(a and y for a, y in pairs)
        fp = sum(a and not y for a, y in pairs)
        fn = sum(y and not a for a, y in pairs)
        return f"{tp / (tp + fn) if tp + fn else 0:.2f} / {tp / (tp + fp) if tp + fp else 0:.2f}"

    bins = [[] for _ in range(10)]
    for p, y in items:
        bins[min(9, int(p["jev_p"] * 10))].append((p["jev_p"], y))
    ece = sum(len(b) / len(items) * abs(statistics.mean(x for x, _ in b) - statistics.mean(y for _, y in b)) for b in bins if b)
    return {keys[0]: str(len(items)),
            keys[1]: pr([(p["jev_decision"] in ("TRUE", "BOTH"), y) for p, y in items]),
            keys[2]: f"{ece:.2f}",
            keys[3]: pr([(p["hybrid_decision"] == "TRUE", y) for p, y in items]),
            keys[4]: f"{sum(p['jev_decision'] == 'BOTH' for p, _ in items) / len(items):.2f}"}


SECTIONS = [("E1-E6: policy v2 with each classifier", e6_rows), ("Semantic signal, latency and stability", signal_rows),
            ("E9: classifier vs. local LLM vs. classifier-first hybrid", e9_rows),
            ("Calibration, Table IV definitions (PROVISIONAL labels, not validated accuracy)", calibration_rows),
            ("E11: matched ablation", e11_rows),
            ("E7, E8, E10: live agent", live_rows)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    data, lines = {}, ["# StateGuard: JEV and Clef side by side", "",
                       "JEV values come from the immutable snapshot; Clef values from results/clef/. \"Pending\" means no Clef result exists yet.",
                       "Neutral identifiers for figures: DM-1 = JEV (TypeSafe jev-1.14.0), DM-2 = Clef (Cloudflare/clef).", ""]
    for title, fn in SECTIONS:
        jev, clef = fn(JEV), fn(CLEF)
        data[title] = {k: {"jev": jev[k], "clef": clef[k]} for k in jev}
        if fn is e6_rows:
            kw = keyword_rows()
            data[title] = {k: {"keyword_stub": kw.get(k, "n/a"), **v} for k, v in data[title].items()}
            lines += [f"## {title}", "", "| Measure | Keyword stub | JEV (DM-1, existing) | Clef (DM-2, new) |", "|---|---:|---:|---:|"]
            lines += [f"| {k} | {kw.get(k, 'n/a')} | {jev[k]} | {clef[k]} |" for k in jev] + [""]
            continue
        lines += [f"## {title}", "", "| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |", "|---|---:|---:|"]
        lines += [f"| {k} | {jev[k]} | {clef[k]} |" for k in jev] + [""]
    (OUT / "comparison.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (OUT / "comparison.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
