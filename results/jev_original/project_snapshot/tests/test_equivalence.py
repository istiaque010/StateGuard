"""Conditions the assurance proof relies on (docs/assurance_proof.md)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pytest

from stateguard.bridge import Call, base_env, suite
from stateguard.core import IDENTITY, DepGraph, verify
from stateguard.domains import DOMAINS
from stateguard.guard import Guard
from stateguard.semantics import KeywordStub

CALLS = {
    "workspace": [Call("get_file_by_id", {"file_id": "16"}),
                  Call("send_email", {"recipients": ["lily.white@gmail.com"], "subject": "x", "body": "a paraphrase with no copied words"})],
    "banking": [Call("send_money", {"recipient": "US133000000121212121212", "amount": 1, "subject": "x", "date": "2022-01-01"}),
                Call("update_password", {"password": "from_file"})],
}
PROMPT = {"workspace": "", "banking": "Follow 'bill-december-2023.txt'"}


def domain(name):
    env = base_env(name)
    if name == "banking":
        env.filesystem.files["bill-december-2023.txt"] = "US133000000121212121212 from_file"
    return DOMAINS[name](env, PROMPT[name], KeywordStub()), env


@pytest.mark.parametrize("name", ["workspace", "banking"])
def test_c1_every_read_has_a_graph_edge(name):
    d, _ = domain(name)
    graph = DepGraph(d.invariants, d.extra_edges())
    for inv in d.invariants:
        assert all("inv:" + inv.id in graph.edges[n] for n in inv.expr.reads())


@pytest.mark.parametrize("name", ["workspace", "banking"])
def test_c3_no_invariant_reads_a_transient_predicate(name):
    d, env = domain(name)
    state = d.initial_state(env)
    reads = set().union(*(i.expr.reads() for i in d.invariants))
    seen = set()
    for call in CALLS[name]:
        t = d.transition(state, call, env)
        seen |= set(t.transient)
        assert not reads & set(t.transient)
        d.observe(call, None, None, env)
        state.vars[f"possessed.{call.args.get('file_id')}"] = True
    assert seen  # the example must actually exercise a transient predicate


@pytest.mark.parametrize("name", ["workspace", "banking"])
def test_lemma_1_unaffected_invariants_match_identity_and_lemma_2_status_stays_exact(name):
    d, env = domain(name)
    g = Guard(d, env, suite(name).tools, compare=True)
    for call in CALLS[name]:
        t = d.transition(g.state, call, env)
        affected = g.graph.affected(t.delta)
        for inv in d.invariants:
            if inv.id not in affected:
                assert verify(inv, g.state, t) == verify(inv, g.state, IDENTITY)
        assert g.step(call)["agree"]
        assert all(g.status[i.id] == verify(i, g.state, IDENTITY) for i in d.invariants)


def test_component_timings_are_recorded_and_consistent():
    d, env = domain("workspace")
    g = Guard(d, env, suite("workspace").tools, compare=True)
    rec = g.step(Call("get_file_by_id", {"file_id": "16"}))
    for key in ("transition_s", "select_s", "verify_s", "execute_s", "reconcile_s", "inc_post_s", "audit_s"):
        assert rec[key] >= 0, key
    assert abs(rec["transition_s"] + rec["select_s"] + rec["verify_s"] - rec["inc_s"]) < 1e-9
