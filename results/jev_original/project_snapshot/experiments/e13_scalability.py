"""E13: scalability of incremental verification with policy size (Fig. 5). Run on an idle machine.

Extends E5's synthetic workload with more policy sizes and more steps. Each invariant reads 3 random variables;
each action writes 3 and the shared hub variable; a fraction of invariants also read the hub. Reports, per size and
hub fraction, median full and incremental verification time per step (95% bootstrap CI) and invariant checks per step.
"""
import argparse
import statistics

from common import save
from e5_timing import synthetic_run

SIZES = (10, 30, 100, 300, 1000, 3000, 5000)
HUBS = (0.0, 0.1, 0.5)


def steps_for(n):
    return 200 if n <= 1000 else (80 if n <= 3000 else 50)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=20261123)
    args = parser.parse_args()
    rows = []
    for hub in HUBS:
        for n in SIZES:
            row = synthetic_run(n, hub, steps_for(n), args.seed)
            row["checks_full"] = n
            rows.append(row)
            print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
    save("e13_scalability", {"rows": rows, "sizes": SIZES, "hub_fractions": HUBS,
                             "disagreements": sum(r["disagreements"] for r in rows)})


if __name__ == "__main__":
    main()
