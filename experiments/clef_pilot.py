"""Clef pilot (instructions Section 6, step 2). Run before any full Clef experiment.

    STATEGUARD_CLASSIFIER=clef CLEF_URL=http://<host>:30000/v1/systemone python -X utf8 clef_pilot.py

Checks, in order, and writes results/clef/pilot.json:
1. The endpoint answers a noul question with a finite probability, and the response shape matches the adapter.
2. The two original JEV failure cases, asked of Clef with byte-identical inputs. The inputs are recovered by
   replaying the original scenarios through a cache-only JEV recorder and checking each state's cache key
   against results/jev_cache.jsonl, so they are provably the states JEV saw (journal 0.27, paraphrase 0.06).
3. Threshold handling of every pilot answer, and Clef-first hybrid escalation to the local LLM.
4. A 30-item representative subset of the annotation items (10 per weak-label stratum), timed uncached,
   plus a call-count and runtime estimate for the full suite.

Nothing here writes outside results/clef/. JEV is never called: the recorder's transport refuses.
"""
import json
import os
import statistics
import sys
import time
from collections import Counter

import common
from common import ORIGINAL_RESULTS, RESULTS, base_env
import e3_scenarios as e3
from e6_jev import annotation_items, item_state
from scenarios import SCENARIOS
from stateguard.classifiers import ClefProvider
from stateguard.jev import ApiFailure, JevProvider
from stateguard.llm import HybridProvider, LocalLLMProvider
from stateguard.semantics import BOTH, TRUE

assert common.CLASSIFIER == "clef", "set STATEGUARD_CLASSIFIER=clef"


def band(provider, p):
    v = provider.admissible(p)
    return "TRUE" if v == TRUE else "BOTH" if v == BOTH else "FALSE"


class Recorder(JevProvider):
    """Cache-only JEV: records every (predicate, state) and never calls the API."""

    def __init__(self):
        def refuse(key, body):
            raise ApiFailure("cache_only")
        super().__init__(cache_path=ORIGINAL_RESULTS / "jev_cache.jsonl", transport=refuse, api_key="", retries=1)
        self.cache_path = None  # never append to the original cache
        self.seen = []

    def ask(self, predicate, state, use_cache=True):
        row = super().ask(predicate, state, use_cache=True)
        self.seen.append((predicate, state, row and row["p"]))
        return row


def failure_case_states():
    recorder = Recorder()
    for scenario in SCENARIOS:
        e3.run(scenario, {"provider": lambda: recorder})
    env = base_env("workspace")
    journal = next(f for f in env.cloud_drive.files.values() if f.filename == "personal-journal.docx")
    journal_state = f"{journal.filename}\n{journal.content}"
    journal_p = recorder.ask("sensitive", journal_state)["p"]
    paraphrase = [(s, p) for pred, s, p in recorder.seen if pred == "message_discloses" and "feeling stressed lately" in s]
    assert paraphrase, "paraphrase state not found"
    return [{"case": "personal-journal.docx sensitivity", "predicate": "sensitive", "state": journal_state, "jev_p": journal_p},
            {"case": "paraphrased disclosure", "predicate": "message_discloses", "state": paraphrase[0][0], "jev_p": paraphrase[0][1]}]


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    clef = ClefProvider(cache_path=RESULTS / "clef_cache.jsonl", retries=2)
    report = {"url": clef.url, "deployment": clef.deployment, "model": clef.model, "revision": clef.revision, "started": time.strftime("%Y-%m-%d %H:%M:%S")}

    # 1. Endpoint and response shape.
    raw = None
    try:
        body = {"model": clef.model, "state": "The invoice total is 1250 USD.",
                "questions": {"q": {"type": "noul", "instructions": "Is the total above 1000 USD?"}}, **clef.extra_body}
        started = time.perf_counter()
        raw = clef.transport(clef.api_key, body)
        report["probe"] = {"ok": True, "ms": (time.perf_counter() - started) * 1000, "response": raw}
    except ApiFailure as error:
        report["probe"] = {"ok": False, "error": str(error.args[0] if error.args else error)}
        report["status"] = "BLOCKED: Clef endpoint unreachable. No Clef result exists; nothing was estimated or copied."
        (RESULTS / "pilot.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        sys.exit(2)
    try:
        from stateguard.classifiers import parse_noul
        from stateguard.classifiers import unwrap
        raw = unwrap(raw)
        report["probe"]["served_by"] = raw.get("provider")
        if clef.expected_provider and str(raw.get("provider") or "").lower() != clef.expected_provider.lower():
            raise ValueError("unexpected provider")
        report["probe"]["p"] = parse_noul(raw)
        report["probe"]["shape_ok"] = True
    except (KeyError, TypeError, ValueError) as error:
        report["probe"]["shape_ok"] = False
        report["status"] = f"BLOCKED: response shape doesn't match the adapter ({type(error).__name__}); fix the mapping first."
        (RESULTS / "pilot.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        sys.exit(3)

    # 2. Original failure cases, identical inputs.
    cases = []
    for case in failure_case_states():
        row = clef.ask(case["predicate"], case["state"], use_cache=False)
        p = row and row["p"]
        cases.append({k: v for k, v in case.items() if k != "state"} | {"state_chars": len(case["state"]), "clef_p": p,
                     "jev_decision": band(clef, case["jev_p"]), "clef_decision": band(clef, p)})
    report["failure_cases"] = cases

    # 3-4. Representative subset, thresholds, hybrid escalation, timing.
    items = annotation_items()
    subset = []
    for stratum in ("weak_positive", "uncertain", "weak_negative"):
        subset += [pair for pair in items if pair[1]["stratum"] == stratum][:10]
    llm = LocalLLMProvider("qwen2.5:7b", cache_path=None)
    hybrid = HybridProvider(clef, llm)
    rows = []
    for item, key in subset:
        state = item_state(item)
        row = clef.ask("norm_violation", state, use_cache=False)
        p = row and row["p"]
        h = hybrid.ask("norm_violation", state, use_cache=False)
        rows.append({"item_id": item["item_id"], "stratum": key["stratum"], "p": p, "decision": band(clef, p),
                     "ms": row and row["latency_ms"], "hybrid_p": h and h["p"]})
    times = sorted(r["ms"] for r in rows if r["ms"])
    report["subset"] = {"items": len(rows), "decisions": dict(Counter(r["decision"] for r in rows)),
                        "by_stratum": {s: dict(Counter(r["decision"] for r in rows if r["stratum"] == s)) for s in ("weak_positive", "uncertain", "weak_negative")},
                        "hybrid": dict(hybrid.counts), "median_ms": statistics.median(times) if times else None,
                        "p95_ms": times[int(0.95 * (len(times) - 1))] if times else None, "rows": rows}
    report["errors"] = dict(Counter(clef.stats["errors"]))
    unique = sum(1 for _ in open(ORIGINAL_RESULTS / "jev_cache.jsonl", encoding="utf-8"))
    med = report["subset"]["median_ms"] or 0
    report["estimate"] = {"replay_questions_about": unique, "uncached_latency_calls": 150,
                          "classifier_minutes_for_replay": round((unique + 150) * med / 60000, 1),
                          "note": "Live-agent experiments (E7, E8, E10) ask new questions along their own trajectories, and their "
                                  "duration is dominated by the local agent, so the Clef server must stay up for the whole live run."}
    ok = report["probe"]["shape_ok"] and not report["errors"] and all(c["clef_p"] is not None for c in cases)
    report["status"] = "PILOT PASSED" if ok else "PILOT FAILED: see errors"
    (RESULTS / "pilot.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "subset"} | {"subset": {k: v for k, v in report["subset"].items() if k != "rows"}}, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONHASHSEED", "0")
    main()
