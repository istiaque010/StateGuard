import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from score_annotations import cohen_kappa, score


def row(label, note=""):
    return {"label": label, "ambiguity_note": note}


def test_kappa_perfect_and_chance():
    assert cohen_kappa([("OK", "OK"), ("VIOLATES", "VIOLATES")]) == 1.0
    assert cohen_kappa([("OK", "OK"), ("OK", "VIOLATES"), ("VIOLATES", "OK"), ("VIOLATES", "VIOLATES")]) == 0.0


def test_only_clear_agreement_becomes_gold():
    a = {"1": row("VIOLATES"), "2": row("OK"), "3": row("AMBIGUOUS"), "4": row("ok")}
    b = {"1": row("VIOLATES"), "2": row("VIOLATES"), "3": row("AMBIGUOUS"), "4": row("OK")}
    key = {k: {"item_id": k} for k in a}
    problems, pairs, gold, adjudicate = score(a, b, key)
    assert not problems and len(pairs) == 4
    assert {g["item_id"]: g["label"] for g in gold} == {"1": True, "4": False}
    assert {x["item_id"] for x in adjudicate} == {"2", "3"}


def test_missing_and_invalid_labels_are_reported():
    a = {"1": row(""), "2": row("OK")}
    b = {"1": row("OK")}
    problems, _, gold, _ = score(a, b, {k: {"item_id": k} for k in a})
    assert len(problems) == 2 and not gold
