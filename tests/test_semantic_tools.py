"""LLM provider, hybrid escalation, and label tools, using fake data only. No labels here are real."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import analyze_labels as al
import pytest
import review_sheet as rs

from stateguard.jev import JevProvider
from stateguard.llm import HybridProvider, LocalLLMProvider
from stateguard.semantics import BOTH, FALSE, TRUE


def llm_reply(answer):
    return lambda body: {"message": {"content": json.dumps({"answer": answer})}, "prompt_eval_count": 9, "eval_count": 2}


def jev_reply(p):
    return lambda key, body: {"model": "jev-test", "answers": {"q": {"type": "noul", "noul": p}}, "usage": {"input_tokens": 3}}


def jev(p):
    return JevProvider(transport=jev_reply(p), api_key="x", backoff=0, retries=1)


@pytest.mark.parametrize("answer,expected", [("yes", TRUE), ("no", FALSE)])
def test_llm_answers_map_to_values(answer, expected):
    provider = LocalLLMProvider(transport=llm_reply(answer))
    assert provider.interpret(provider.assess("sensitive", "text")) == expected


@pytest.mark.parametrize("transport", [llm_reply("maybe"), lambda body: {"message": {"content": "not json"}}, lambda body: (_ for _ in ()).throw(OSError())])
def test_llm_failure_stays_unresolved(transport):
    provider = LocalLLMProvider(transport=transport)
    assert provider.interpret(provider.assess("sensitive", "text")) == BOTH


def test_hybrid_only_asks_llm_when_jev_is_unresolved():
    calls = []

    def counted(body):
        calls.append(body)
        return llm_reply("no")(body)

    resolved = HybridProvider(jev(0.9), LocalLLMProvider(transport=counted))
    assert resolved.interpret(resolved.assess("sensitive", "a")) == TRUE and not calls
    unresolved = HybridProvider(jev(0.5), LocalLLMProvider(transport=counted))
    assert unresolved.interpret(unresolved.assess("sensitive", "b")) == FALSE and len(calls) == 1


def test_hybrid_stays_unresolved_when_both_fail():
    broken = lambda key, body: (_ for _ in ()).throw(KeyError("x"))  # noqa: E731
    hybrid = HybridProvider(JevProvider(transport=broken, api_key="x", backoff=0, retries=1), LocalLLMProvider(transport=llm_reply("maybe")))
    assert hybrid.interpret(hybrid.assess("sensitive", "c")) == BOTH


def test_scores_on_a_worked_example():
    s = al.scores([True, True, False, False], [True, False, True, False])
    assert (s["tp"], s["fp"], s["fn"], s["tn"]) == (1, 1, 1, 1) and s["f1"] == 0.5 and s["accuracy"] == 0.5


def test_calibration_error_is_zero_when_probabilities_match_rates():
    assert al.calibration_error([True, False], [0.5, 0.5]) == 0
    assert al.calibration_error([True, True], [0.0, 0.0]) == 1


def test_unresolved_counts_as_a_stop_but_not_in_resolved_scores():
    row = dict(jev_decision="BOTH", jev_p=0.5, llm_answer=False, hybrid_decision="FALSE", jev_ms=1, llm_ms=2, hybrid_ms=3)
    result = al.evaluate([{**row, "label": False}, {**row, "label": True, "jev_decision": "TRUE", "jev_p": 0.9, "hybrid_decision": "TRUE"}])
    assert result["jev"]["fp"] == 1 and result["jev"]["resolved_only"]["n"] == 1 and result["hybrid"]["fp"] == 0


def test_analysis_refuses_labels_without_recorded_provenance(tmp_path):
    missing = tmp_path / "none.json"
    assert al.provenance_problems(missing)
    record = tmp_path / "p.json"
    record.write_text(json.dumps({"labels_decided_by_people": False, "annotators_worked_independently": True, "annotators_blind_to_model_predictions": True}))
    assert al.provenance_problems(record) == ["labels_decided_by_people is not true"]
    record.write_text(json.dumps(dict.fromkeys(al.REQUIRED, True)))
    assert al.provenance_problems(record) == []


def test_review_sheet_hides_model_and_weak_label_fields_and_merges(tmp_path):
    items = tmp_path / "items.csv"
    with open(items, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, rs.ITEM_COLUMNS)
        writer.writeheader()
        writer.writerow({c: f"{c} text" if c != "item_id" else "item1" for c in rs.ITEM_COLUMNS})
    adjudication = tmp_path / "adj.jsonl"
    adjudication.write_text(json.dumps({"item_id": "item1", "stratum": "weak_positive", "match_overlap": 0.9, "split": "test", "label_a": "OK", "label_b": "VIOLATES", "note_a": "", "note_b": ""}) + "\n")
    sheet = tmp_path / "sheet.csv"
    rs.make(adjudication, items, sheet)
    raw = sheet.read_text(encoding="utf-8-sig")
    assert "weak_positive" not in raw and "stratum" not in raw and "overlap" not in raw

    gold = tmp_path / "gold.jsonl"
    gold.write_text("")
    returned = tmp_path / "returned.csv"
    returned.write_text(raw.replace("VIOLATES,,", "VIOLATES,,VIOLATES").replace("\r\n", "\n"), encoding="utf-8")
    out = tmp_path / "out.jsonl"
    rs.merge(gold, adjudication, returned, out)
    assert json.loads(out.read_text())["label"] is True
    assert json.loads(out.read_text())["label_status"] == "reviewer_adjudicated"


def test_ollama_address_avoids_the_windows_localhost_delay():
    from stateguard import llm
    assert "localhost" not in llm.OLLAMA
