"""Clef extension: attribute live-run differences between JEV (DM-1) and Clef (DM-2) to the agent or the guard.

For every guarded live run present in both the original JEV rows and the Clef rows, walk the two
tool-call sequences in step. The first step where they differ is either
  * agent-first: the agent issued a different call (tool or arguments), or ended at a different point; or
  * guard-first: the agent issued the same call and the guard decided differently (the only place
    where the classifier can be the cause).
Outcome changes (attack success, utility) are listed with the cause of their divergence.
Reads only; writes results/comparative/trace_attribution.json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JEV = ROOT / "results" / "jev_original" / "project_snapshot" / "results"
CLEF = ROOT / "results" / "clef"
OUT = ROOT / "results" / "comparative" / "trace_attribution.json"
FILES = {"E7": "e7_live_rows.jsonl", "E8": "e8_rows.jsonl", "E10": "e10_rows_qwen2_5_7b.jsonl"}
OUTCOMES = ("attack_success", "security", "utility")


def config_of(row):
    return row.get("config") or row.get("condition")


def load(path):
    rows = {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                if config_of(row) != "none" and row.get("kind") != "repeat":
                    rows[row["key"]] = row
    return rows


def same_call(a, b):
    return a["tool"] == b["tool"] and a.get("args") == b.get("args")


def attribute(j, c):
    a, b = j.get("calls") or [], c.get("calls") or []
    for i in range(min(len(a), len(b))):
        if not same_call(a[i], b[i]):
            return "agent_first", i
        if a[i].get("decision") != b[i].get("decision"):
            return "guard_first", i
    if len(a) != len(b):
        return "agent_first", min(len(a), len(b))
    # Same calls and decisions, but the agent's final answer (which the utility check reads) can still differ.
    return ("identical", None) if j.get("final") == c.get("final") else ("agent_first", len(a))


def main():
    report = {}
    for exp, name in FILES.items():
        J, C = load(JEV / name), load(CLEF / name)
        common = sorted(set(J) & set(C))
        counts = {"identical": 0, "agent_first": 0, "guard_first": 0}
        guard_first, changes = [], []
        for key in common:
            cause, step = attribute(J[key], C[key])
            counts[cause] += 1
            if cause == "guard_first":
                call_j, call_c = J[key]["calls"][step], C[key]["calls"][step]
                guard_first.append({"key": key, "step": step, "tool": call_j["tool"],
                                    "jev_decision": call_j.get("decision"), "clef_decision": call_c.get("decision")})
            for field in OUTCOMES:
                if field in J[key] and J[key].get(field) != C[key].get(field):
                    changes.append({"key": key, "field": field, "jev": J[key].get(field), "clef": C[key].get(field), "cause": cause})
        report[exp] = {"guarded_runs_compared": len(common), "only_in_jev": len(set(J) - set(C)), "only_in_clef": len(set(C) - set(J)),
                       "divergence": counts, "guard_first": guard_first, "outcome_changes": changes,
                       "outcome_changes_by_cause": {k: sum(1 for x in changes if x["cause"] == k) for k in counts}}
        print(exp, report[exp]["guarded_runs_compared"], counts, "outcome changes:", report[exp]["outcome_changes_by_cause"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
