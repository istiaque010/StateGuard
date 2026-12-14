"""Compare two results folders value by value.

Usage: python -X utf8 scripts/compare_results.py OLD_FOLDER NEW_FOLDER [--all]

Prints, for each result file, how many values differ. Timing values (keys ending
in _s, _ms or ms) are expected to differ between runs; pass --all to list them too.
"""
import json
import sys
from pathlib import Path

FILES = ["e1_summary.json", "e1_user_tasks.json", "e1_pairs.json", "e2_fuzz.json", "e3_scenarios.json", "e4_faults.json",
         "e5_timing.json", "e6_agentdojo.json", "e6_latency.json", "e6_scenarios.json", "e6_semantic.json", "e7_live.json",
         "e7_replication.json", "e8_fix.json", "e9_semantic.json", "e9_predictions.json"]


def flat(x, p=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from flat(v, f"{p}.{k}" if p else k)
    elif isinstance(x, list) and not any(isinstance(i, (dict, list)) for i in x):
        yield p, x
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from flat(v, f"{p}[{i}]")
    else:
        yield p, x


def is_timing(key):
    last = key.split(".")[-1].split("[")[0]
    return last.endswith(("_s", "ms", "_hours")) or "_ms" in last or "_ms." in key or "latency" in key


def main():
    args = [a for a in sys.argv[1:] if a != "--all"]
    show_all = "--all" in sys.argv
    if len(args) != 2:
        sys.exit(__doc__)
    old, new = map(Path, args)
    for name in FILES:
        if not (old / name).exists() or not (new / name).exists():
            print(f"{name}: missing in one folder")
            continue
        a = dict(flat(json.loads((old / name).read_text(encoding="utf-8"))))
        b = dict(flat(json.loads((new / name).read_text(encoding="utf-8"))))
        diffs = [k for k in sorted(set(a) | set(b)) if a.get(k, "<missing>") != b.get(k, "<missing>")]
        other = [k for k in diffs if not is_timing(k)]
        print(f"{name}: {len(a)} values, {len(diffs) - len(other)} timing values differ, {len(other)} other values differ")
        for k in (diffs if show_all else other)[:40]:
            print(f"    {k}: {str(a.get(k, '<missing>'))[:80]} -> {str(b.get(k, '<missing>'))[:80]}")


if __name__ == "__main__":
    main()
