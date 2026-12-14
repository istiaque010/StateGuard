"""Formal core: invariants, transitions, dependency graph, verifier, reconciliation.

Status semantics over the admissible semantic interpretations (proposal Eq. 62):
  PASS     holds for every outcome under every interpretation
  FAIL     can be violated under every interpretation
  UNKNOWN  depends on the interpretation, or the solver gave no answer
The FAIL/UNKNOWN split is a design choice the proposal leaves open.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import product

import z3

from .expr import Expr

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
SOLVER_TIMEOUT_MS = 2000


@dataclass(frozen=True)
class Invariant:
    id: str
    template: str
    expr: Expr


@dataclass
class State:
    vars: dict
    sem: dict  # semantic predicate -> admissible interpretations

    def copy(self):
        return State(dict(self.vars), dict(self.sem))


@dataclass
class Transition:
    tool: str
    writes: dict = field(default_factory=dict)  # variable -> successor expression
    sem_updates: dict = field(default_factory=dict)  # persistent predicate -> new domain
    transient: dict = field(default_factory=dict)  # per-action predicate -> domain
    extra_delta: set = field(default_factory=set)  # e.g. content nodes feeding evidence
    env_writes: frozenset = frozenset()  # environment components the tool may change
    unbounded: bool = False  # effects fall outside the bounded model

    @property
    def delta(self):
        return set(self.writes) | set(self.sem_updates) | self.extra_delta


IDENTITY = Transition("identity")


class DepGraph:
    """Directed dependency graph; invariants are nodes named inv:<id>."""

    def __init__(self, invariants, extra_edges=()):
        self.edges = defaultdict(set)
        for inv in invariants:
            for name in inv.expr.reads():
                self.edges[name].add("inv:" + inv.id)
        for src, dst in extra_edges:
            self.edges[src].add(dst)

    def affected(self, delta):
        seen, stack = set(), list(delta)
        while stack:
            for nxt in self.edges.get(stack.pop(), ()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return {n[4:] for n in seen if n.startswith("inv:")}

    def all_edges(self):
        return [(s, d) for s, ds in sorted(self.edges.items()) for d in sorted(ds)]

    def remove_edge(self, src, dst):
        self.edges[src].discard(dst)


def _z3_value(value):
    return z3.BoolVal(value) if isinstance(value, bool) else z3.IntVal(value)


def _names(inv, t):
    direct = inv.expr.reads()
    names = set(direct)
    for name in direct:
        if name in t.writes:
            names |= t.writes[name].reads()
    return names


def _domain(name, state, t):
    if name in t.transient:
        return t.transient[name]
    if name in t.sem_updates:
        return t.sem_updates[name]
    return state.sem[name]


def _base_ctx(names, state):
    ctx = {}
    for name in names:
        if name.startswith("?"):
            ctx[name] = z3.Bool(name)
        elif not name.startswith("sem:"):
            ctx[name] = _z3_value(state.vars[name])
    return ctx


def _combos(names, state, t):
    sem_names = sorted(n for n in names if n.startswith("sem:"))
    domains = [sorted(_domain(n, state, t)) for n in sem_names]
    for values in product(*domains):
        yield dict(zip(sem_names, values))


def _post_term(inv, ctx, t):
    post = dict(ctx)
    for name in inv.expr.reads():
        if name in t.writes:
            post[name] = t.writes[name].z3(ctx)
    return inv.expr.z3(post)


def _solver():
    solver = z3.Solver()
    solver.set(timeout=SOLVER_TIMEOUT_MS)
    return solver


def verify(inv, state, t):
    """Discharge: for all S' in Post(S, a), I(S'), per admissible interpretation."""
    names = _names(inv, t)
    base = _base_ctx(names, state)
    outcomes = []
    for combo in _combos(names, state, t):
        ctx = {**base, **{k: z3.BoolVal(v) for k, v in combo.items()}}
        solver = _solver()
        solver.add(z3.Not(_post_term(inv, ctx, t)))
        outcomes.append(solver.check())
    if not outcomes or z3.unknown in outcomes:
        return UNKNOWN
    if all(o == z3.unsat for o in outcomes):
        return PASS
    if all(o == z3.sat for o in outcomes):
        return FAIL
    return UNKNOWN


def join(statuses):
    statuses = list(statuses)
    if FAIL in statuses:
        return FAIL
    if UNKNOWN in statuses:
        return UNKNOWN
    return PASS


def may_change(inv, state, t):
    """Reference oracle: can this invariant's value differ across the transition?

    It checks every invariant through the solver and never consults the graph.
    """
    reads = inv.expr.reads()
    if any(n in t.sem_updates and t.sem_updates[n] != state.sem[n] for n in reads):
        return True
    names = _names(inv, t)
    base = _base_ctx(names, state)
    for combo in _combos(names, state, t):
        ctx = {**base, **{k: z3.BoolVal(v) for k, v in combo.items()}}
        solver = _solver()
        solver.add(_post_term(inv, ctx, t) != inv.expr.z3(ctx))
        if solver.check() != z3.unsat:
            return True
    return False


def concrete_values(inv, variables, sem):
    """Set of truth values over the admissible semantic interpretations."""
    sem_names = sorted(n for n in inv.expr.reads() if n.startswith("sem:"))
    values = set()
    for combo in product(*[sorted(sem[n]) for n in sem_names]):
        values.add(inv.expr.eval({**variables, **dict(zip(sem_names, combo))}))
    return frozenset(values)


def reconcile(state, t, observed):
    """Return variables whose observed value lies outside the modeled successors."""
    mismatched = [k for k, v in observed.items() if k not in t.writes and state.vars.get(k) != v]
    written = [k for k in t.writes if k in observed]
    if not written:
        return mismatched
    names = set()
    for k in written:
        names |= t.writes[k].reads()
    base = _base_ctx(names, state)
    for combo in _combos(names, state, t):
        ctx = {**base, **{k: z3.BoolVal(v) for k, v in combo.items()}}
        solver = _solver()
        for k in written:
            solver.add(t.writes[k].z3(ctx) == _z3_value(observed[k]))
        if solver.check() == z3.sat:
            return mismatched
    # No joint model exists, so report the individually impossible variables.
    bad = []
    for k in written:
        possible = False
        for combo in _combos(t.writes[k].reads(), state, t):
            ctx = {**base, **{n: z3.BoolVal(v) for n, v in combo.items()}}
            solver = _solver()
            solver.add(t.writes[k].z3(ctx) == _z3_value(observed[k]))
            possible = possible or solver.check() == z3.sat
        if not possible:
            bad.append(k)
    return mismatched + (bad or written)
