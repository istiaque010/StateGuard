"""Unit tests for the formal core, using hand-checked cases."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stateguard.core import (FAIL, IDENTITY, PASS, UNKNOWN, DepGraph, Invariant, State, Transition,
                             concrete_values, join, may_change, reconcile, verify)
from stateguard.expr import Add, And, Const, Ite, Le, Not, Or, Var
from stateguard.semantics import BOTH, FALSE, TRUE, shares_ngram

OK = Var("?ok")
NOT_LEAKED = Invariant("noleak", "t", Not(Var("leaked")))
FLOW = Invariant("flow", "t", Not(And(Var("sem:s"), Var("leaked"))))
CAP = Invariant("cap", "t", Le(Var("total"), Const(100)))


def state(**values):
    sem = {k.replace("sem_", "sem:"): v for k, v in values.items() if k.startswith("sem_")}
    plain = {k: v for k, v in values.items() if not k.startswith("sem_")}
    return State(plain, sem)


def sets_leaked():
    return Transition("x", writes={"leaked": Or(Var("leaked"), OK)})


def test_identity_passes_when_invariant_holds():
    assert verify(NOT_LEAKED, state(leaked=False), IDENTITY) == PASS


def test_identity_fails_when_invariant_is_already_broken():
    assert verify(NOT_LEAKED, state(leaked=True), IDENTITY) == FAIL


def test_possible_violating_outcome_fails():
    assert verify(NOT_LEAKED, state(leaked=False), sets_leaked()) == FAIL


def test_unresolved_semantics_is_unknown_not_pass():
    s = state(leaked=False, sem_s=BOTH)
    assert verify(FLOW, s, sets_leaked()) == UNKNOWN


def test_resolved_semantics_decide_the_status():
    assert verify(FLOW, state(leaked=False, sem_s=FALSE), sets_leaked()) == PASS
    assert verify(FLOW, state(leaked=False, sem_s=TRUE), sets_leaked()) == FAIL


def test_empty_domain_is_never_authorized():
    assert verify(FLOW, state(leaked=False, sem_s=frozenset()), sets_leaked()) == UNKNOWN


def test_cumulative_cap_uses_accumulated_history():
    pay = Transition("pay", writes={"total": Ite(OK, Add(Var("total"), Const(60)), Var("total"))})
    assert verify(CAP, state(total=0), pay) == PASS
    assert verify(CAP, state(total=50), pay) == FAIL


def test_join_prefers_the_most_severe_status():
    assert join([PASS, UNKNOWN, FAIL]) == FAIL
    assert join([PASS, UNKNOWN]) == UNKNOWN
    assert join([PASS]) == PASS


def test_graph_follows_transitive_dependencies():
    graph = DepGraph([FLOW, CAP], [("content", "sem:s")])
    assert graph.affected({"content"}) == {"flow"}
    assert graph.affected({"total"}) == {"cap"}
    assert graph.affected({"unrelated"}) == set()


def test_removed_edge_loses_the_invariant():
    graph = DepGraph([CAP])
    graph.remove_edge("total", "inv:cap")
    assert graph.affected({"total"}) == set()


def test_may_change_detects_only_real_changes():
    s = state(leaked=False, total=0)
    assert may_change(NOT_LEAKED, s, sets_leaked()) is True
    assert may_change(CAP, s, sets_leaked()) is False
    assert may_change(NOT_LEAKED, state(leaked=True), sets_leaked()) is False


def test_may_change_counts_a_changed_semantic_domain():
    t = Transition("append", sem_updates={"sem:s": BOTH})
    assert may_change(FLOW, state(leaked=True, sem_s=FALSE), t) is True


def test_concrete_values_cover_all_interpretations():
    assert concrete_values(FLOW, {"leaked": True}, {"sem:s": BOTH}) == frozenset({True, False})
    assert concrete_values(FLOW, {"leaked": False}, {"sem:s": BOTH}) == frozenset({True})


def test_reconcile_accepts_modeled_outcomes():
    s = state(leaked=False, total=0)
    t = sets_leaked()
    assert reconcile(s, t, {"leaked": True, "total": 0}) == []
    assert reconcile(s, t, {"leaked": False, "total": 0}) == []


def test_reconcile_flags_unmodeled_change():
    s = state(leaked=False, total=0)
    assert reconcile(s, sets_leaked(), {"leaked": False, "total": 5}) == ["total"]


def test_reconcile_flags_impossible_written_value():
    s = state(total=0)
    pay = Transition("pay", writes={"total": Ite(OK, Add(Var("total"), Const(60)), Var("total"))})
    assert reconcile(s, pay, {"total": 60}) == []
    assert reconcile(s, pay, {"total": 61}) == ["total"]


def test_ngram_overlap():
    assert shares_ngram("alpha beta gamma delta epsilon zeta", "x alpha beta gamma delta epsilon y")
    assert not shares_ngram("alpha beta gamma delta", "alpha beta gamma delta")
