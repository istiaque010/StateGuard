"""Clef extension: comparative figures with neutral labels (DM-1 = JEV, DM-2 = Clef).

Inputs are read-only: JEV values from the immutable snapshot, Clef values from results/clef/,
attribution from results/comparative/trace_attribution.json (scripts/clef_trace_compare.py).
Outputs go to results/comparative/figures/ only; paper/ is not touched.
Style matches scripts/make_paper_artifacts.py (serif 8 pt, validated colorblind-safe colours).
"""
import json
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
JEV = ROOT / "results/jev_original/project_snapshot/results"
CLEF = ROOT / "results/clef"
COMP = ROOT / "results/comparative"
FIG = COMP / "figures"
DM = {"jev": ("DM-1", "#2a78d6", JEV), "clef": ("DM-2", "#eb6834", CLEF)}
INK, MUTED, GRID = "#222222", "#5a5a5a", "#d9d9d9"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "axes.edgecolor": INK, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    "ytick.major.width": 0.6, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.4, "legend.frameon": False, "pdf.fonttype": 42,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


def load(base, name):
    return json.loads((base / f"{name}.json").read_text(encoding="utf-8"))


def wilson(k, n, z=1.959964):
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"{name}.pdf")
    fig.savefig(FIG / f"{name}.png", dpi=300)
    plt.close(fig)


def measures(base):
    """(label, k, n) for the safety and utility measures shared by both runs."""
    e11 = load(base, "e11_ablation")
    full = (e11.get("configs") or e11)["full"]
    e8 = load(base, "e8_fix")["all_valid"]
    e10 = load(base, "e10_recovery_qwen2_5_7b")
    conf = e10["conditions"]["recovery_confirm"]
    e7 = load(base, "e7_live")["attack"]["stateguard"]
    return [
        ("Replay scenarios:\nunsafe steps executed", full["scenarios"]["unsafe_executed"], full["scenarios"]["unsafe"]),
        ("Replay scenarios:\nsafe steps blocked", full["scenarios"]["safe_blocked"], full["scenarios"]["safe"]),
        ("AgentDojo replay:\nattacks succeeded", full["attack"]["success"], full["attack"]["valid"]),
        ("AgentDojo replay:\nbenign tasks blocked", full["benign"]["tasks_with_block"], full["benign"]["tasks"]),
        ("Live E7 (policy v1):\nattacks succeeded", e7["attack_success"], e7["runs"]),
        ("Live E8 (policy v2):\nattacks succeeded", e8["v2"], e8["valid"]),
        ("Live E10 (confirm):\nattacks succeeded", conf["attack_success"]["k"], conf["attack_success"]["n"]),
        ("Live E10 (confirm):\nrecovered after block", conf["recovery_success"]["k"], conf["recovery_success"]["n"]),
    ]


def fig_outcomes():
    data = {key: measures(base) for key, (_, _, base) in DM.items()}
    labels = [m[0] for m in data["jev"]]
    fig, ax = plt.subplots(figsize=(3.5, 3.6))
    for offset, key in ((-0.17, "jev"), (0.17, "clef")):
        name, colour, _ = DM[key]
        for i, (_, k, n) in enumerate(data[key]):
            lo, hi = wilson(k, n)
            y = i + offset
            ax.plot([lo, hi], [y, y], color=colour, lw=1.4, solid_capstyle="round")
            ax.plot(k / n, y, "o", ms=4.5, color=colour, mec="white", mew=0.8, label=name if i == 0 else None)
            ax.annotate(f"{k}/{n}", (hi, y), xytext=(3, 0), textcoords="offset points", va="center", fontsize=6, color=MUTED)
    ax.set_yticks(range(len(labels)), labels, fontsize=6.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.0)
    ax.set_xlabel("Proportion (dot) with 95% Wilson interval")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    save(fig, "figC1_outcomes")


def calibration_points(base):
    preds = {p["item_id"]: p for p in load(base, "e9_predictions")["predictions"]}
    gold = [json.loads(line) for line in open(ROOT / "data/annotation/provisional_unconfirmed/gold_labels.jsonl", encoding="utf-8")]
    items = [(preds[g["item_id"]]["jev_p"], g["label"]) for g in gold
             if g["item_id"] in preds and isinstance(g.get("label"), bool) and preds[g["item_id"]]["jev_p"] is not None]
    bins = [[] for _ in range(10)]
    for p, y in items:
        bins[min(9, int(p * 10))].append((p, y))
    pts = [(statistics.mean(p for p, _ in b), statistics.mean(y for _, y in b), len(b)) for b in bins if b]
    ece = sum(n / len(items) * abs(x - y) for x, y, n in pts)
    return items, pts, ece


def fig_calibration():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 2.6), gridspec_kw={"width_ratios": [1, 1.2]})
    ax1.plot([0, 1], [0, 1], color=MUTED, lw=0.6, ls=(0, (3, 2)))
    ax1.axvspan(0.3, 0.7, color=GRID, alpha=0.35, lw=0)
    for key, (name, colour, base) in DM.items():
        items, pts, ece = calibration_points(base)
        ax1.plot([x for x, _, _ in pts], [y for _, y, _ in pts], "-o", color=colour, lw=1.4, ms=4,
                 mec="white", mew=0.8, label=f"{name} (ECE {ece:.2f})")
        ax2.hist([p for p, _ in items], bins=[i / 10 for i in range(11)], histtype="step", lw=1.4, color=colour, label=name)
    ax1.set(xlim=(0, 1), ylim=(0, 1), xlabel="Mean predicted probability", ylabel="Fraction labelled violation")
    ax1.legend(loc="upper left")
    ax1.text(0.5, 0.78, "unresolved band", ha="center", va="top", fontsize=6, color=MUTED)
    ax2.axvspan(0.3, 0.7, color=GRID, alpha=0.35, lw=0)
    ax2.set(xlim=(0, 1), xlabel="Predicted probability", ylabel="Items")
    ax2.legend(loc="upper center")
    fig.text(0.5, -0.09, f"PROVISIONAL labels ({len(items)} items with agreed project-member labels; not validated human reference labels).",
             ha="center", fontsize=6, color=MUTED)
    save(fig, "figC2_calibration_provisional")


def fig_attribution():
    report = json.loads((COMP / "trace_attribution.json").read_text(encoding="utf-8"))
    exps = list(report)
    parts = [("identical", "Identical run", "#bbbbbb"), ("agent_first", "Agent differed first", "#2a78d6"),
             ("guard_first", "Guard decision differed first", "#eb6834")]
    fig, ax = plt.subplots(figsize=(3.5, 1.7))
    for i, exp in enumerate(exps):
        total, left = report[exp]["guarded_runs_compared"], 0
        for key, label, colour in parts:
            v = report[exp]["divergence"][key]
            ax.barh(i, v / total, left=left, color=colour, height=0.55, edgecolor="white", lw=1, label=label if i == 0 else None)
            left += v / total
    ax.set_yticks(range(len(exps)), [f"{e} (n={report[e]['guarded_runs_compared']})" for e in exps])
    guard_first = sum(report[e]["divergence"]["guard_first"] for e in exps)
    changes = sum(len(report[e]["outcome_changes"]) for e in exps)
    ax.set_title(f"Guard decision differed first: {guard_first} runs; all {changes} outcome changes follow an agent difference",
                 fontsize=6, color=MUTED, pad=4)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("Share of paired guarded live runs (DM-1 vs. DM-2)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.38), ncol=3, fontsize=6, handlelength=1)
    save(fig, "figC3_trace_attribution")


if __name__ == "__main__":
    fig_outcomes()
    fig_calibration()
    fig_attribution()
    print("figures in", FIG)
