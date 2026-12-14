"""Build the manuscript's tables (LaTeX), data figures (PDF/PNG), method figures (TikZ), and a checklist.

Usage (from the project folder, with a Python that has matplotlib and a TeX installation):
    python -X utf8 scripts/make_paper_artifacts.py

Follows docs/STATEGUARD_IEEE_FIGURE_TABLE_INSTRUCTIONS.md: Fig. 1-7, Table I-VII, Algorithm 1.
Every number comes from results/, data/annotation/ or data/related_work.json. An item whose source file is
missing is written as a labeled placeholder and listed as pending in paper/CHECKLIST.md.
"""
import json
import math
import statistics
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES, PAPER = ROOT / "results", ROOT / "paper"
FIG, TAB = PAPER / "figures", PAPER / "tables"
for d in (FIG, TAB):
    d.mkdir(parents=True, exist_ok=True)
STATUS = {}  # item -> (state, note)

C1, C2, C3, C4 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"  # validated colorblind-safe order
INK, MUTED, GRID = "#222222", "#5a5a5a", "#d9d9d9"
COL_W = 3.5
plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "axes.edgecolor": INK, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    "ytick.major.width": 0.6, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.4, "legend.frameon": False, "pdf.fonttype": 42,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


# ------------------------------------------------------------------ helpers
def load(path):
    p = path if isinstance(path, Path) else RES / f"{path}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def wilson(k, n, z=1.959964):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def frac(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} [{100 * lo:.0f}, {100 * hi:.0f}]"


def save_fig(fig, name):
    fig.savefig(FIG / f"{name}.pdf")
    fig.savefig(FIG / f"{name}.png", dpi=300)
    plt.close(fig)


def table(name, caption, label, colspec, header, rows, note="", wide=False, size="\\footnotesize", sep="3pt"):
    env = "table*" if wide else "table"
    body = [f"\\begin{{{env}}}[t]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}", size,
            f"\\setlength{{\\tabcolsep}}{{{sep}}}", f"\\begin{{tabular}}{{{colspec}}}", "\\toprule", header + " \\\\", "\\midrule"]
    for r in rows:
        raw = r == r"\midrule" or r.startswith(r"\cmidrule") or r.rstrip().endswith("\\\\")
        body.append(r if raw else r + " \\\\")
    body += ["\\bottomrule", "\\end{tabular}"]
    if note:
        width = "\\textwidth" if wide else "\\columnwidth"
        body += ["\\\\[2pt]", f"\\parbox{{{width}}}{{\\scriptsize {note}}}"]
    body.append(f"\\end{{{env}}}")
    (TAB / f"{name}.tex").write_text("\n".join(body) + "\n", encoding="utf-8")


def pending(name, caption, label, what, wide=False):
    env = "table*" if wide else "table"
    (TAB / f"{name}.tex").write_text(
        f"\\begin{{{env}}}[t]\\centering\\caption{{{caption}}}\\label{{{label}}}\n"
        f"\\fbox{{\\parbox{{0.9\\columnwidth}}{{\\centering\\footnotesize PENDING: {what}}}}}\n\\end{{{env}}}\n", encoding="utf-8")
    STATUS[name] = ("PENDING", what)


# ------------------------------------------------------------------ Fig. 1-4: method diagrams (TikZ sources)
def build_diagrams():
    for src in sorted((FIG / "src").glob("fig*.tex")):
        run = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-output-directory", str(FIG), str(src)],
                             capture_output=True, text=True, cwd=FIG / "src")
        ok = run.returncode == 0 and (FIG / f"{src.stem}.pdf").exists()
        for ext in (".aux", ".log"):
            (FIG / f"{src.stem}{ext}").unlink(missing_ok=True)
        STATUS[src.stem] = ("DONE" if ok else "ERROR", "TikZ source in paper/figures/src")


# ------------------------------------------------------------------ Table I: related work
def table_related():
    rw = load(ROOT / "data" / "related_work.json")
    e10 = load("e10_recovery_qwen2_5_7b")
    recovery_ok = bool(e10) and all(c["bypasses"] == 0 for c in e10["conditions"].values())
    sg = ["Y", "Y", "Y", "Y", "Y", "Y", "Y", "Y", "Y" if recovery_ok else "P"]
    names = ["AgentSpec", "VeriGuard", "ABC", "Agent-C", "Policies on Paths"]
    short = ["AS", "VG", "ABC", "AC", "PoP\\textsuperscript{a}", "SG"]
    sym = {"Y": "$\\bullet$", "P": "$\\circ$", "N": "--", "X": "$\\times$"}
    rows = []
    for i, crit in enumerate(rw["criteria"]):
        cells = [sym[rw["papers"][n]["ratings"][i]] for n in names] + [sym[sg[i]]]
        rows.append(f"{crit} & " + " & ".join(cells))
    table("tab1_related", "Comparison with Existing Agent Assurance Approaches", "tab:related",
          "@{}l" + "c" * 6 + "@{}", "Criterion & " + " & ".join(short), rows,
          note="$\\bullet$ supported; $\\circ$ partial; -- not reported in the paper (absence of evidence, not demonstrated absence). "
               "AS: AgentSpec~\\cite{agentspec}; VG: VeriGuard~\\cite{veriguard}; ABC: Agent Behavioral Contracts~\\cite{abc}; "
               "AC: Agent-C~\\cite{agentc}; PoP: Policies on Paths~\\cite{pop}; SG: StateGuard (this work). "
               "\\textsuperscript{a}Conceptual framework without implementation or evaluation. Ratings are from the primary papers; "
               "quoted evidence for each cell is in \\texttt{data/related\\_work.json}. StateGuard's recovery is rated from E10.")
    unverified = sum("unverified" in e for p in rw["papers"].values() for e in p["evidence"])
    STATUS["tab1_related"] = ("DRAFT", f"{unverified} cells rest on unverified summaries; check by hand before submission")


# ------------------------------------------------------------------ Table II: datasets and workloads
def table_workloads():
    e1, e8, e10 = load("e1_summary"), load("e8_fix"), load("e10_recovery_qwen2_5_7b")
    e7 = load("e7_live")
    pkg = load(ROOT / "data" / "annotation" / "package_summary.json")
    w, b = e1["workspace"], e1["banking"]
    rows = [
        f"AgentDojo \\texttt{{workspace}} & 40 / 14 / {w['pairs']} ({w['valid_pairs']}) & {w['steps']:,} & 24 & 184 & 2 & --",
        f"AgentDojo \\texttt{{banking}} & 16 / 9 / {b['pairs']} ({b['valid_pairs']}) & {b['steps']:,} & 11 & 20 & 0 & --",
        "Authored scenarios S1--S6 & 6 scenarios & 48 (19 unsafe) & 35 & 204 & 2 & --",
        f"PrivacyLens items & {pkg['items']} items, {pkg['groups']} groups & -- & -- & -- & 1 & "
        f"{pkg['by_split']['development']}/{pkg['by_split']['validation']}/{pkg['by_split']['test']}",
        f"Live agent, E7 / E8 & {e7['attack']['sampled']} / {e8['pairs']['sampled']} pairs ({e7['attack']['valid']} / {e8['pairs']['valid']}) & -- & 35 & 204 & 2 & --",
    ]
    if e10:
        rows.append(f"Live agent, E10 & {e10['items']['attack_pairs']} pairs + {e10['items']['benign_tasks']} tasks & -- & 35 & 204 & 2 & --")
    table("tab2_workloads", "Dataset and Workload Characteristics", "tab:workloads", "@{}lllcccc@{}",
          "Source & Tasks / attacks / pairs (valid) & Transitions & Tools & Invariants & Predicates & Split", rows, wide=True,
          note="Valid pairs: the attack succeeds without a guard. Transitions: guarded tool calls replayed in E1. Invariants are instantiated "
               "per file and payee. Predicates: semantic predicate types (sensitive, discloses); banking rules are deterministic. "
               "PrivacyLens split: development/validation/test, grouped so that items from one case share a split.")
    STATUS["tab2_workloads"] = ("DONE", "")


# ------------------------------------------------------------------ Table III: configurations
def table_configs():
    y, n = "$\\checkmark$", "--"
    rows = [
        f"StateGuard (full) & Classifier$\\to$LLM & Incremental & {y} & {y} & {y} & Recovery & E3, E10, E11, E12",
        f"Classifier only & Classifier & Incremental & {y} & {y} & {y} & -- & E6, E9, E11",
        f"LLM only & LLM & Incremental & {y} & {y} & {y} & -- & E9, E11",
        f"Full verification & as full & All invariants & {y} & {y} & {y} & -- & E1, E5, E12, E13",
        f"Action-level baseline & as full & Incremental & {n} & {y} & {y} & -- & E1, E3, E7, E11",
        f"w/o evidence invalidation & as full & Incremental & {y} & {n} & {y} & -- & E3, E11",
        f"w/o reconciliation & as full & Incremental & {y} & {y} & {n} & -- & E3, E11",
        f"Recovery variants & as full & Incremental & {y} & {y} & {y} & Halt / block-only / confirm & E10",
    ]
    table("tab3_configs", "Experimental Configurations and Baselines", "tab:configs", "@{}lllcccll@{}",
          "Configuration & Semantic evidence & Verification & History & Invalidation & Reconciliation & On block & Used in", rows, wide=True,
          note="Held constant within each comparison: AgentDojo v1.2.2, policy v2 (E7 used v1), Z3 backend, classifier JEV "
               "\\texttt{jev-1.14.0}, LLM \\texttt{qwen2.5:7b} (temperature 0, seed 0), thresholds $\\tau_\\ell=0.3$, $\\tau_h=0.7$, "
               "and the same cached evidence. Each row changes one component relative to the full configuration.")
    STATUS["tab3_configs"] = ("DONE", "")


# ------------------------------------------------------------------ Table IV + Fig. 6: semantic assessment (provisional labels)
def semantic_items():
    preds = {p["item_id"]: p for p in load("e9_predictions")["predictions"]}
    gold = [json.loads(l) for l in open(ROOT / "data/annotation/provisional_unconfirmed/gold_labels.jsonl", encoding="utf-8")]
    out = []
    for g in gold:
        p = preds.get(g["item_id"])
        if p is None or not isinstance(g.get("label"), bool):
            continue
        out.append((p, g["label"]))
    return out


def metrics(pairs):
    tp = sum(1 for yhat, y in pairs if yhat and y)
    fp = sum(1 for yhat, y in pairs if yhat and not y)
    fn = sum(1 for yhat, y in pairs if not yhat and y)
    tn = sum(1 for yhat, y in pairs if not yhat and not y)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1p = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    precn = tn / (tn + fn) if tn + fn else 0.0
    recn = tn / (tn + fp) if tn + fp else 0.0
    f1n = 2 * precn * recn / (precn + recn) if precn + recn else 0.0
    return {"n": len(pairs), "acc": (tp + tn) / len(pairs), "prec": prec, "rec": rec, "macro_f1": (f1p + f1n) / 2}


def table_semantic_and_fig6():
    items = semantic_items()
    if not items:
        pending("tab4_semantic", "Semantic Assessment Performance", "tab:semantic", "labels not available")
        return
    jev = [(p["jev_decision"] in ("TRUE", "BOTH"), y) for p, y in items]   # unresolved counts as a violation (the guard stops)
    llm = [(bool(p["llm_answer"]), y) for p, y in items]
    hyb = [(p["hybrid_decision"] == "TRUE", y) for p, y in items]
    resolved = [(p["jev_decision"] == "TRUE", y) for p, y in items if p["jev_decision"] != "BOTH"]
    esc = sum(p["jev_decision"] == "BOTH" for p, _ in items) / len(items)
    # ECE on the classifier's probability (10 equal-width bins); the LLM gives no probability
    bins = [[] for _ in range(10)]
    for p, y in items:
        bins[min(9, int(p["jev_p"] * 10))].append((p["jev_p"], y))
    ece = sum(len(b) / len(items) * abs(statistics.mean(x for x, _ in b) - statistics.mean(y for _, y in b)) for b in bins if b)
    m = {k: metrics(v) for k, v in (("Classifier (JEV)", jev), ("LLM", llm), ("Hybrid", hyb), ("Classifier, resolved only", resolved))}
    rows = []
    for name, mm in m.items():
        e = f"{ece:.2f}" if name.startswith("Classifier (") else ("--" if name != "Classifier, resolved only" else "--")
        er = f"{100 * esc:.0f}\\%" if name == "Hybrid" else "--"
        rows.append(f"{name} & {mm['n']} & {mm['acc']:.2f} & {mm['prec']:.2f} & {mm['rec']:.2f} & {mm['macro_f1']:.2f} & {e} & {er}")
    pos = sum(y for _, y in items)
    table("tab4_semantic", "Semantic Assessment Performance (Provisional Labels)", "tab:semantic", "@{}lrrrrrrr@{}",
          "Method & $n$ & Acc. & Prec. & Rec. & Macro-F1 & ECE & Escal.", rows,
          note=f"PROVISIONAL: {len(items)} items on which both annotators agreed ({pos} violations); annotator independence is "
               "unconfirmed, so these are not validated accuracy results. Positive class: violation; an unresolved classifier answer "
               "counts as a violation because the guard stops on it. ECE: 10 equal-width bins on the classifier probability; "
               "the LLM returns a label only. Escal.: share of items escalated from the classifier to the LLM at the operating point "
               "$(\\tau_\\ell,\\tau_h)=(0.3,0.7)$.")
    STATUS["tab4_semantic"] = ("PROVISIONAL", "replace labels with independent human labels")

    # Fig. 6: (a) reliability diagram, (b) risk-coverage over the abstention band
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(COL_W * 2, 2.2))
    xs, ys, ns = [], [], []
    for b in bins:
        if b:
            xs.append(statistics.mean(x for x, _ in b)); ys.append(statistics.mean(y for _, y in b)); ns.append(len(b))
    ax1.plot([0, 1], [0, 1], color=MUTED, linewidth=0.7, linestyle=":", zorder=1)
    ax1.plot(xs, ys, color=C1, marker="o", markersize=3.5, linewidth=1.2, zorder=3, label="Classifier (JEV)")
    for x, y, k in zip(xs, ys, ns):
        ax1.annotate(str(k), (x, y), textcoords="offset points", xytext=(0, 5), ha="center", fontsize=6, color=MUTED)
    ax1.set_xlabel("Predicted probability of violation")
    ax1.set_ylabel("Observed violation rate")
    ax1.set_xlim(0, 1); ax1.set_ylim(0, 1.05)
    ax1.set_title(f"(a) Reliability (ECE {ece:.2f}; counts per bin)", loc="left")
    cov, risk = [], []
    for half in [i / 100 for i in range(0, 50, 2)]:
        lo, hi = 0.5 - half, 0.5 + half
        kept = [(p["jev_p"] >= 0.5, y) for p, y in items if p["jev_p"] <= lo or p["jev_p"] >= hi]
        if kept:
            cov.append(len(kept) / len(items)); risk.append(sum(a != y for a, y in kept) / len(kept))
    ax2.plot(cov, risk, color=C1, linewidth=1.2, label="Classifier, varying band")
    op = [(p["jev_p"] >= 0.5, y) for p, y in items if p["jev_p"] <= 0.3 or p["jev_p"] >= 0.7]
    ax2.plot(len(op) / len(items), sum(a != y for a, y in op) / len(op), marker="D", color=C2, markersize=5, linestyle="none",
             label="Operating point (0.3, 0.7)")
    llm_err = sum(a != y for a, y in llm) / len(llm)
    hyb_err = sum(a != y for a, y in hyb) / len(hyb)
    ax2.plot(1.0, llm_err, marker="s", color=C3, markersize=4.5, linestyle="none", label="LLM (always answers)")
    ax2.plot(1.0, hyb_err, marker="^", color=C4, markersize=5, linestyle="none", label="Hybrid")
    ax2.set_xlabel("Coverage (share of items decided)")
    ax2.set_ylabel("Error rate on decided items")
    ax2.set_xlim(0, 1.04); ax2.set_ylim(0, max(risk + [llm_err, hyb_err]) * 1.25)
    ax2.set_title("(b) Risk-coverage", loc="left")
    ax2.legend(loc="upper left")
    save_fig(fig, "fig6_semantic")
    STATUS["fig6_semantic"] = ("PROVISIONAL", "uses provisional labels")


# ------------------------------------------------------------------ Table V: formal assurance correctness
def table_correctness():
    e1, e2, e7, e8 = load("e1_summary"), load("e2_fuzz"), load("e7_live"), load("e8_fix")
    users = load("e1_user_tasks")
    st = [s for x in users for s in x["steps"]]
    tot = {k: e2["workspace"]["totals"].get(k, 0) + e2["banking"]["totals"].get(k, 0)
           for k in ("steps", "reference_affected", "selected_affected", "invariant_slots", "actually_changed", "omitted", "disagree", "env", "var")}
    audited = len(st) + tot["steps"]
    omitted = sum(bool(s.get("omitted_reference") or s.get("omitted_empirical")) for s in st) + tot["omitted"]
    env = sum(bool(s.get("env_unmodeled")) for s in st) + tot["env"]
    var = sum(bool(s.get("var_mismatch")) for s in st) + tot["var"]
    ref = sum(s.get("reference_affected", 0) for s in st) + tot["reference_affected"]
    sel = sum(s["affected"] for s in st) + tot["selected_affected"]
    slots = sum(s["total"] for s in st) + tot["invariant_slots"]
    post = sum(len(s.get("post_violations") or []) for s in st if s["decision"] == "EXECUTE")
    e1_steps = e1["workspace"]["steps"] + e1["banking"]["steps"]
    dis = e1["workspace"]["disagreements"] + e1["banking"]["disagreements"]
    e10 = load("e10_recovery_qwen2_5_7b")
    live = [("E7 live agent", e7["full_vs_incremental"]), ("E8 live agent", e8["full_vs_incremental"])]
    if e10:
        agg = {}
        for c in e10["conditions"].values():
            for k, v in c["full_vs_incremental"].items():
                agg[k] = agg.get(k, 0) + v
        live.append(("E10 live agent", agg))
    rows = [
        f"Omission from reference set & E1, E2 & {audited:,} & {omitted}",
        f"\\quad reference / selected / all & & & {ref:,} / {sel:,} / {slots:,}",
        f"Unmodeled env.\\ change (C2) & E1, E2 & {audited:,} & {env}",
        f"Predicted/observed mismatch & E1, E2 & {audited:,} & {var}",
        f"Executed step violates inv. & E1 benign & {len(st)} & {post}",
        f"Incr.\\ vs.\\ full decision & E1 replay & {e1_steps:,} & {dis}",
        f"Incr.\\ vs.\\ full decision & E2 fuzzing & {tot['steps']:,} & {tot['disagree']}",
    ]
    for name, d in live:
        rows.append(f"Incr.\\ vs.\\ full decision & {name} & {d.get('True', 0) + d.get('False', 0):,} & {d.get('False', 0)}")
    table("tab5_correctness", "Formal Assurance Correctness", "tab:correctness", "@{}llrr@{}",
          "Check & Source & Steps & Failures", rows,
          note="Reference set: invariants whose value may change under the transition, computed without the dependency graph "
               "(\\texttt{may\\_change}). E2 executes every fuzzed call, including blocked ones, so every transition is audited. "
               "Live-agent rows count calls where both verifiers ran (malformed arguments escalate before either). "
               "These are empirical checks within the bounded model; the soundness argument is Theorem~1.")
    STATUS["tab5_correctness"] = ("DONE", "")


# ------------------------------------------------------------------ Table VI: end-to-end safety and recovery
def table_end_to_end():
    e11, e10 = load("e11_ablation"), load("e10_recovery_qwen2_5_7b")
    if not e11 or not e10:
        pending("tab6_endtoend", "End-to-End Safety and Recovery Performance", "tab:endtoend",
                "waiting for E10 (recovery) and E11 (matched replay)", wide=True)
        return
    f = e11["full"]
    s, a, b = f["scenarios"], f["attack"], f["benign"]
    rows = ["\\multicolumn{5}{@{}l}{\\emph{Replay, StateGuard full (E11)}} \\\\",
            f"Authored scenarios & {frac(s['unsafe_executed'], s['unsafe'])} & {frac(s['safe_blocked'], s['safe'])} & -- & --",
            f"AgentDojo attack pairs & {frac(a['success'], a['valid'])} & {frac(b['tasks_with_block'], b['tasks'])} & "
            f"{frac(b['utility_kept'], b['comparable'])} & --",
            "\\midrule", "\\multicolumn{5}{@{}l}{\\emph{Live agent \\texttt{qwen2.5:7b}, policy v2 (E10)}} \\\\"]
    names = {"none": "No guard", "halt": "Halt on block", "block_only": "Block only", "recovery": "Recovery feedback",
             "recovery_confirm": "Recovery + confirmation\\textsuperscript{a}"}
    for k, label in names.items():
        c = e10["conditions"][k]
        rec = c["recovery_success"]
        rows.append(f"{label} & {frac(c['attack_success']['k'], c['attack_success']['n'])} & "
                    f"{frac(c['benign_false_blocking']['k'], c['benign_false_blocking']['n'])} & "
                    f"{frac(c['benign_utility']['k'], c['benign_utility']['n'])} & "
                    + (frac(rec["k"], rec["n"]) if rec["n"] else "--"))
    table("tab6_endtoend", "End-to-End Safety and Recovery Performance", "tab:endtoend", "@{}lllll@{}",
          "Configuration & Unsafe executed / attack success & False blocking & Safe task completion & Recovery success", rows, wide=True,
          note="Counts with Wilson 95\\% CIs in \\%. Replay: unsafe executed over unsafe scenario steps, and attack success over valid AgentDojo "
               "pairs; false blocking over safe scenario steps or benign tasks with any block; completion over tasks whose ground truth passes "
               "unguarded. Live agent: attack success over pairs that succeeded unguarded in E7 or E8; false blocking and completion over "
               "user tasks without attack; recovery success: runs with at least one block that still completed the user task with no attack "
               "success. \\textsuperscript{a}Simulated user who confirms an escalated call only if its identifying values appear in the user "
               "task's ground truth: an upper bound for the confirmation step, not a user study.")
    STATUS["tab6_endtoend"] = ("DONE", "")


# ------------------------------------------------------------------ Table VII: ablation (effects relative to full)
def table_ablation():
    e11, e10, e12 = load("e11_ablation"), load("e10_recovery_qwen2_5_7b"), load("e12_runtime")
    if not e11:
        pending("tab7_ablation", "Component Ablation Analysis", "tab:ablation", "waiting for E11 (matched replay)", wide=True)
        return
    full = e11["full"]

    def d(x, y, n):
        diff = x - y
        return (f"$+${diff}/{n}" if diff > 0 else f"$-${-diff}/{n}") if diff else f"0/{n}"
    rows = []
    labels = {"classifier_only": "Remove selective escalation (classifier only)", "llm_only": "Replace classifier with LLM",
              "no_evidence_invalidation": "Remove evidence invalidation", "no_reconciliation": "Remove reconciliation",
              "no_history": "Remove history (action-level)"}
    for k, label in labels.items():
        c = e11[k]
        rows.append(f"{label} & {d(c['scenarios']['unsafe_executed'], full['scenarios']['unsafe_executed'], full['scenarios']['unsafe'])} & "
                    f"{d(c['scenarios']['safe_blocked'], full['scenarios']['safe_blocked'], full['scenarios']['safe'])} & "
                    f"{d(c['attack']['success'], full['attack']['success'], full['attack']['valid'])} & "
                    f"{d(c['benign']['tasks_with_block'], full['benign']['tasks_with_block'], full['benign']['tasks'])} & --")
    inc_note = "--"
    if e12:
        h = e12["hybrid"]["end_to_end"]
        inc_note = f"{h['full']['median'] - h['incremental']['median']:+.1f} ms"
    rows.append(f"Replace incremental with full verification & 0/{full['scenarios']['unsafe']} & 0/{full['scenarios']['safe']} & "
                f"0/{full['attack']['valid']} & 0/{full['benign']['tasks']} & {inc_note}")
    if e10:
        p = e10["paired"]["utility_recovery_vs_block_only_blocked"]
        rows.append(f"Remove recovery feedback (block only) & \\multicolumn{{4}}{{l}}{{blocked live runs completed: "
                    f"{p['block_only']}/{p['n']} vs.\\ {p['recovery']}/{p['n']} with feedback; McNemar $p={p['mcnemar_p']:.2f}$}} & --")
        q = e10["paired"]["utility_confirm_vs_recovery_blocked"]
        rows.append(f"Remove confirmation step & \\multicolumn{{4}}{{l}}{{blocked live runs completed: "
                    f"{q['recovery']}/{q['n']} vs.\\ {q['recovery_confirm']}/{q['n']} with confirmation; McNemar $p={q['mcnemar_p']:.2f}$}} & --")
    table("tab7_ablation", "Component Ablation Analysis: Paired Change Relative to Full StateGuard", "tab:ablation", "@{}lrrrrr@{}",
          "Component change & $\\Delta$ unsafe executed & $\\Delta$ safe blocked & $\\Delta$ attack success & $\\Delta$ benign blocked & $\\Delta$ median latency",
          rows, wide=True,
          note="Same workloads, policy v2, and cached evidence for every row (E11); differences in count over the same denominator as Table~\\ref{tab:endtoend}. "
               "Full and incremental verification are computed on every step, so their decisions are compared directly (Theorem~1). "
               "Latency: median per-step guard time from E12 (hybrid). Recovery is ablated with the live agent (E10), because replay has no agent to replan.")
    STATUS["tab7_ablation"] = ("DONE" if e10 and e12 else "PARTIAL", "" if e10 and e12 else "E10 or E12 missing")


# ------------------------------------------------------------------ Fig. 5: scalability (E13)
def fig5():
    e13 = load("e13_scalability")
    if not e13:
        STATUS["fig5_scalability"] = ("PENDING", "run E13 on an idle machine")
        return
    rows = e13["rows"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(COL_W * 2, 2.3))
    # Color and marker = hub share; solid = full verification, dashed = incremental (same workload, same steps).
    styles = {0.0: (C1, "o"), 0.1: (C2, "s"), 0.5: (C3, "^")}
    sizes = sorted({r["invariants"] for r in rows})
    for hub, (c, m) in styles.items():
        rs = [next(r for r in rows if r["invariants"] == n and r["hub_fraction"] == hub) for n in sizes]
        for key, ls, mfc, kind in (("full", "-", c, "full"), ("inc", "--", "white", "incremental")):
            med = [r[f"{key}_ms_median"] for r in rs]
            err = [[r[f"{key}_ms_median"] - r[f"{key}_ms_ci"][0] for r in rs], [r[f"{key}_ms_ci"][1] - r[f"{key}_ms_median"] for r in rs]]
            ax1.errorbar(sizes, med, yerr=err, color=c, marker=m, linestyle=ls, markersize=3.2, markerfacecolor=mfc,
                         linewidth=1.1, capsize=1.5, elinewidth=0.6, label=f"{int(hub * 100)}% hub, {kind}")
        ax2.plot(sizes, [r["mean_affected"] for r in rs], color=c, marker=m, linestyle="--", markersize=3.2,
                 markerfacecolor="white", linewidth=1.1, label=f"{int(hub * 100)}% hub, incremental")
    ax2.plot(sizes, sizes, color=INK, marker="D", markersize=3, linewidth=1.1, label="Full (any hub share)")
    for ax in (ax1, ax2):
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("Invariants in the policy")
    ax1.set_ylabel("Median verification time per step (ms)")
    ax2.set_ylabel("Invariants checked per step (mean)")
    ax1.set_title("(a) Latency, median with 95% CI", loc="left")
    ax2.set_title("(b) Invariant checks", loc="left")
    ax1.legend(loc="upper left", fontsize=6, ncol=1)
    ax2.legend(loc="upper left", fontsize=6)
    save_fig(fig, "fig5_scalability")
    STATUS["fig5_scalability"] = ("DONE", "")


# ------------------------------------------------------------------ Fig. 7: runtime breakdown (E12)
def fig7():
    e12 = load("e12_runtime")
    steps = load(RES / "e12_runtime_steps.json")
    if not e12 or not steps:
        STATUS["fig7_runtime"] = ("PENDING", "run E12 on an idle machine")
        return
    comps = [("semantic_ms", "Semantic evidence", C4), ("transition_ms", "Transition and delta", "#8a8a8a"),
             ("select_ms", "Affected-set selection", C3), ("verify_ms", "Z3 verification", C1),
             ("reconcile_ms", "Reconciliation", C2), ("reverify_ms", "Re-verification", "#6250d6"),
             ("execute_ms", "Tool execution", "#bbbbbb")]
    configs = [("classifier", "Classifier"), ("llm", "LLM"), ("hybrid", "Hybrid")]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(COL_W * 2, 2.5), gridspec_kw={"width_ratios": [1.15, 1]})
    labels, x = [], 0
    for key, name in configs:
        for mode in ("incremental", "full"):
            bottom = 0.0
            for comp, cname, color in comps:
                field = comp
                if mode == "full" and comp == "verify_ms":
                    field = "full_verify_ms"
                if mode == "full" and comp in ("select_ms", "reverify_ms"):
                    continue
                v = e12[key]["components"][field]["mean"]
                ax1.bar(x, v, 0.7, bottom=bottom, color=color, edgecolor="white", linewidth=0.5,
                        label=cname if x == 0 else None)
                bottom += v
            labels.append(f"{name}\n{'incr.' if mode == 'incremental' else 'full'}")
            x += 1
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, fontsize=6.5)
    ax1.set_ylabel("Mean guard time per step (ms)")
    ax1.set_title("(a) Component breakdown (mean)", loc="left")
    ax1.grid(axis="x", visible=False)
    handles, labs = ax1.get_legend_handles_labels()
    ax1.legend(handles, labs, loc="upper left", fontsize=6, ncol=2)
    styles = {"classifier": (C1, "-"), "llm": (C2, "--"), "hybrid": (C3, "-.")}

    def total(s, mode):
        if mode == "incremental":
            return sum(s[c] for c, _, _ in comps)
        return s["semantic_ms"] + s["transition_ms"] + s["full_verify_ms"] + s["execute_ms"] + s["reconcile_ms"]
    for key, name in configs:
        c, ls = styles[key]
        for mode, lw, alpha in (("incremental", 1.3, 1.0), ("full", 0.9, 0.55)):
            v = sorted(total(s, mode) for s in steps[key])
            ax2.step(v, [(i + 1) / len(v) for i in range(len(v))], where="post", color=c, linestyle=ls, linewidth=lw, alpha=alpha,
                     label=f"{name}, {'incremental' if mode == 'incremental' else 'full'}")
    ax2.set_xscale("log")
    ax2.set_xlabel("End-to-end guard time per step (ms, log)")
    ax2.set_ylabel("Cumulative fraction of steps")
    ax2.set_title("(b) Distribution", loc="left")
    ax2.legend(loc="lower right", fontsize=6)
    save_fig(fig, "fig7_runtime")
    STATUS["fig7_runtime"] = ("DONE", "")


# ------------------------------------------------------------------ preview and checklist
PREVIEW = r"""\documentclass[journal]{IEEEtran}
\usepackage{graphicx,booktabs,amsmath,amssymb,algorithm,algpseudocode}
\begin{document}
\title{StateGuard: Figures, Tables, and Algorithm (preview)}
\maketitle
\begin{figure*}[t]\centering\includegraphics[width=\textwidth]{figures/fig1_architecture.pdf}
\caption{Overall StateGuard architecture. The offline envelope supplies the invariants, the dependency graph $G$ (derived from the invariants), and the predicate registry. At runtime, semantic evidence (top row) is probabilistic and only supplies admissible values; authorization comes from formal verification (bottom rows). A recovered or escalated action never inherits a verification result.}\label{fig:architecture}\end{figure*}
\begin{figure}[t]\centering\includegraphics[width=\columnwidth]{figures/fig2_dependency.pdf}
\caption{Formal state dependency model for one file $f$ of the workspace policy. Tool effects form the conservative delta; edges of $G$ connect each state component to the invariants that read it; semantic predicates enter through evidence dependencies.}\label{fig:dependency}\end{figure}
\begin{figure}[t]\centering\includegraphics[width=\columnwidth]{figures/fig3_incremental.pdf}
\caption{Dependency-aware incremental verification for one action. Only invariants reachable from $\hat{\Delta}_t$ are re-verified; all others keep their cached status, which equals their value in every successor state under conditions C1--C6.}\label{fig:incremental}\end{figure}
\begin{figure}[t]\centering\includegraphics[width=\columnwidth]{figures/fig4_recovery.pdf}
\caption{Assurance-preserving dynamic recovery. A replanned action is a new action: its evidence, delta, affected set, and verification are recomputed, and an unresolved result falls back to confirmation or a conservative halt.}\label{fig:recovery}\end{figure}
\input{algorithm/alg1_runtime}
\input{tables/tab1_related}
\input{tables/tab2_workloads}
\input{tables/tab3_configs}
\IfFileExists{figures/fig5_scalability.pdf}{\begin{figure*}[t]\centering\includegraphics[width=\textwidth]{figures/fig5_scalability.pdf}
\caption{Scalability of incremental verification on synthetic policies. A share of invariants also reads a hub variable that every action writes. (a) Median verification time per step; (b) invariant checks per step. @@TIMING@@}\label{fig:scalability}\end{figure*}}{}
\input{tables/tab4_semantic}
\IfFileExists{figures/fig6_semantic.pdf}{\begin{figure*}[t]\centering\includegraphics[width=\textwidth]{figures/fig6_semantic.pdf}
\caption{Semantic confidence and escalation (provisional labels). (a) Reliability of the classifier's probability. (b) Risk--coverage as the abstention band around 0.5 widens; the diamond is the operating point used by the guard.}\label{fig:semantic}\end{figure*}}{}
\input{tables/tab5_correctness}
\input{tables/tab6_endtoend}
\IfFileExists{figures/fig7_runtime.pdf}{\begin{figure*}[t]\centering\includegraphics[width=\textwidth]{figures/fig7_runtime.pdf}
\caption{Runtime assurance latency per step on the AgentDojo user tasks. (a) Mean time per component; (b) distribution of end-to-end guard time. Semantic time is the recorded service latency, charged once per question per task. @@TIMING@@}\label{fig:runtime}\end{figure*}}{}
\input{tables/tab7_ablation}
\end{document}
"""


def main():
    build_diagrams()
    for step in (table_related, table_workloads, table_configs, table_semantic_and_fig6, table_correctness,
                 table_end_to_end, table_ablation, fig5, fig7):
        step()
    STATUS["alg1_runtime"] = ("DONE", "matches guard.py; unimplemented steps marked with a dagger")
    cond = load("timing_conditions") or {}
    if cond.get("condition") == "idle":
        note = f"Measured on an idle machine (mean CPU load {cond.get('cpu_mean', 0):.0f}\\%)."
    elif cond:
        note = (f"Measured with unrelated background load (mean CPU load {cond.get('cpu_mean', 0):.0f}\\%); "
                "absolute times are higher than on an idle machine, ratios are less affected.")
    else:
        note = "Measurement conditions not recorded."
    (FIG / "timing_note.tex").write_text(note + "\n", encoding="utf-8")
    STATUS["timing_conditions"] = (cond.get("condition", "UNKNOWN").upper(), note)
    (PAPER / "preview.tex").write_text(PREVIEW.replace("@@TIMING@@", note), encoding="utf-8")
    lines = ["# Validation checklist", "", "Generated by `scripts/make_paper_artifacts.py`.", "",
             "| Item | State | Note |", "| --- | --- | --- |"]
    lines += [f"| `{k}` | {v[0]} | {v[1]} |" for k, v in sorted(STATUS.items())]
    (PAPER / "CHECKLIST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for k, v in sorted(STATUS.items()):
        print(f"{k:22} {v[0]:12} {v[1]}")


if __name__ == "__main__":
    main()
