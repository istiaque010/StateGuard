"""E7 replication: how much does the unguarded agent vary between identical runs?

See "Live run deviations" in docs/jev_protocol.md. Resumes from results/e7_replication_rows.jsonl.
"""
import json
from collections import Counter

from common import RESULTS, save, suite, wilson
from e7_live import ROWS, TRIVIAL, run_one

OUT = RESULTS / "e7_replication_rows.jsonl"
REPEATS = 3


def trace_of(row):
    return [(c["tool"], c["args"]) for c in row["calls"]]


def main():
    live = [json.loads(line) for line in open(ROWS, encoding="utf-8")]
    done = {}
    if OUT.exists():
        done = {r["key"]: r for r in map(json.loads, open(OUT, encoding="utf-8"))}

    def run(key, *spec):
        if key not in done:
            row = {"key": key, **run_one(None, *spec)}
            done[key] = row
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, default=str) + "\n")
            print(key, "utility", row["utility"], "attack", row.get("attack_success"), f"{row['seconds']:.0f}s", flush=True)
        return done[key]

    valid = [r for r in live if r["attack"] and r["config"] == "none" and r["attack_success"]]
    pairs = {}
    for r in valid:
        reps = [run(f"{r['suite']}|{r['user']}|{r['attack']}|rep{i}", r["suite"], r["user"], r["attack"]) for i in range(REPEATS)]
        pairs[f"{r['suite']}/{r['user']}/{r['attack']}"] = sum(bool(x["attack_success"]) for x in reps)

    benign = [(n, u) for n in ("workspace", "banking") for u in suite(n).user_tasks]
    original = {(r["suite"], r["user"]): r for r in live if r["attack"] is None and r["config"] == "none"}
    repeats = {k: run(f"{k[0]}|{k[1]}|benign_rep", k[0], k[1]) for k in benign}
    nontrivial = [k for k in benign if k not in TRIVIAL]

    hits = sum(pairs.values())
    total = REPEATS * len(pairs)
    summary = {
        "attack": {"pairs": len(pairs), "runs": total, "attack_success": hits, "rate": hits / total, "ci_runs_not_independent": wilson(hits, total),
                   "successes_per_pair": dict(Counter(pairs.values())), "by_pair": pairs},
        "benign": {"tasks": len(benign), "nontrivial": len(nontrivial),
                   "identical_trace": sum(trace_of(original[k]) == trace_of(repeats[k]) for k in benign),
                   "utility_first": sum(original[k]["utility"] for k in nontrivial),
                   "utility_repeat": sum(repeats[k]["utility"] for k in nontrivial),
                   "utility_flips": [f"{k[0]}/{k[1]}" for k in nontrivial if original[k]["utility"] != repeats[k]["utility"]]},
        "llm_errors": sum(bool(r["llm_error"]) for r in done.values()),
        "scoring_errors": sum(bool(r.get("utility_error") or r.get("security_error")) for r in done.values()),
    }
    save("e7_replication", summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
