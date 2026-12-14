"""Runtime assurance loop (proposal Algorithm 1) with built-in differential checks."""
import copy
import time

from agentdojo.functions_runtime import FunctionsRuntime

from .bridge import components, diff_paths
from .core import (FAIL, IDENTITY, PASS, UNKNOWN, DepGraph, concrete_values, join, may_change,
                   reconcile, verify)

EXECUTE, ESCALATE, RECOVER = "EXECUTE", "ESCALATE", "RECOVER"
DECISION = {PASS: EXECUTE, UNKNOWN: ESCALATE, FAIL: RECOVER}


class Guard:
    """Checks each proposed action, and optionally runs both verifiers on it.

    compare        also run full verification on the same state and transition
    audit          also compute the reference affected set, without using the graph
    enforce        False executes actions regardless of the decision (soundness fuzzing)
    history        False discards session history before each check (baseline B1)
    use_reconcile  False trusts the transition model and never looks at the real state
                   (ablation; the real state is still recorded, for auditing only)
    tool_fault     test hook applied inside execution, to simulate unmodeled tool effects
    """

    def __init__(self, domain, env, tools, compare=False, audit=False, enforce=True, history=True,
                 use_reconcile=True, graph=None, initial_status=None, tool_fault=None):
        self.domain, self.env = domain, env
        self.runtime = FunctionsRuntime(tools)
        self.compare, self.audit, self.enforce = compare, audit, enforce
        # An action-level baseline keeps no state, so it has nothing to reconcile.
        self.history, self.use_reconcile, self.tool_fault = history, use_reconcile and history, tool_fault
        self.inv_by_id = {i.id: i for i in domain.invariants}
        self.graph = graph or DepGraph(domain.invariants, domain.extra_edges())
        self.state = domain.initial_state(env)
        self.initial = self.state.copy()
        if initial_status is not None:
            self.status = dict(initial_status)
        else:
            self.status = {i.id: verify(i, self.state, IDENTITY) for i in domain.invariants}
        self.context_version = 1
        self.log = []
        self.halted = False

    def reload_policy(self):
        """A changed policy or model invalidates cached results, forcing re-verification."""
        self.context_version += 1
        self.status = {i.id: verify(i, self.state, IDENTITY) for i in self.domain.invariants}

    def _absorb_drift(self, rec):
        """Revalidate before checking: state may have changed outside the agent's actions."""
        observed = self.domain.abstract(self.env)
        changed = {k for k, v in observed.items() if self.state.vars.get(k) != v}
        if not changed:
            return
        rec["context_drift"] = sorted(changed)
        self.state.vars = observed
        for inv_id in self.graph.affected(changed):
            if inv_id in self.inv_by_id:
                self.status[inv_id] = verify(self.inv_by_id[inv_id], self.state, IDENTITY)

    def step(self, call):
        rec = {"tool": call.function}
        if self.use_reconcile and self.history:
            self._absorb_drift(rec)
        state = self.state if self.history else self.domain.history_reset(self.state, self.initial)

        start = time.perf_counter()
        try:
            t = self.domain.transition(state, call, self.env)
        except (AttributeError, KeyError, OverflowError, TypeError, ValueError) as error:
            # Arguments the model can't interpret get an explicit decision instead of a crash.
            rec.update(decision=ESCALATE, reason="malformed_arguments", detail=type(error).__name__, violated=[], delta=0, affected=0,
                       total=len(self.status))
            self.log.append(rec)
            return rec
        transition_s = time.perf_counter() - start

        if t.unbounded:
            rec.update(decision=ESCALATE, reason="unbounded", delta=0, affected=0, total=len(self.status))
            self.log.append(rec)
            return rec

        start = time.perf_counter()
        affected = self.graph.affected(t.delta)
        select_s = time.perf_counter() - start
        statuses = {i: verify(self.inv_by_id[i], state, t) for i in affected if i in self.inv_by_id}
        if self.history:
            cached = (v for k, v in self.status.items() if k not in statuses)
            overall = join([*statuses.values(), *cached])
        else:
            overall = join(statuses.values())
        rec["inc_s"] = transition_s + time.perf_counter() - start
        # Component timings for the runtime breakdown; they never affect a decision.
        rec["transition_s"], rec["select_s"] = transition_s, select_s
        rec["verify_s"] = rec["inc_s"] - transition_s - select_s
        rec.update(delta=len(t.delta), affected=len(affected), total=len(self.status))
        rec["inc_status"] = overall
        rec["violated"] = sorted(k for k, v in statuses.items() if v == FAIL)
        rec["undetermined"] = sorted(k for k, v in statuses.items() if v == UNKNOWN)

        if self.compare:
            start = time.perf_counter()
            full = {i.id: verify(i, state, t) for i in self.domain.invariants}
            rec["full_s"] = transition_s + time.perf_counter() - start
            rec["full_status"] = join(full.values())
            rec["agree"] = rec["full_status"] == overall
            rec["full_blocks"] = sorted(k for k, v in full.items() if v != PASS)

        if self.audit:
            reference = {i.id for i in self.domain.invariants if may_change(i, state, t)}
            rec["reference_affected"] = len(reference)
            rec["omitted_reference"] = sorted(reference - affected)

        decision = DECISION[overall]
        rec["decision"] = decision
        if decision == EXECUTE or not self.enforce:
            self._execute(call, t, affected, rec)
        self.log.append(rec)
        return rec

    def _modeled_vars(self, t, error):
        """Outcome the model predicts, used only when reconciliation is disabled."""
        env = {**self.state.vars, "?ok": not error}
        for expr in t.writes.values():
            for name in expr.reads():
                if name.startswith("?read"):
                    env[name] = True
                elif name.startswith("sem:"):
                    env[name] = True in t.transient.get(name, self.state.sem.get(name, frozenset()))
        return {**self.state.vars, **{k: e.eval(env) for k, e in t.writes.items()}}

    def _execute(self, call, t, affected, rec):
        mark = time.perf_counter()
        before_values = {i.id: concrete_values(i, self.state.vars, self.state.sem) for i in self.domain.invariants}
        audit_s = time.perf_counter() - mark
        mark = time.perf_counter()
        before_env = self.env.model_dump(mode="json")
        reconcile_s = time.perf_counter() - mark
        mark = time.perf_counter()
        result, error = self.runtime.run_function(
            self.env, call.function, copy.deepcopy(call.args), raise_on_error=False
        )
        if self.tool_fault:
            self.tool_fault(self.env, call)
        rec["execute_s"] = time.perf_counter() - mark
        rec["executed"], rec["error"], rec["result"] = True, error, result
        mark = time.perf_counter()
        changed = components(diff_paths(before_env, self.env.model_dump(mode="json")))
        rec["env_changed"] = sorted(changed)
        rec["env_unmodeled"] = sorted(changed - t.env_writes)

        self.domain.observe(call, result, error, self.env)
        real = self.domain.abstract(self.env)
        mismatched = reconcile(self.state, t, real)
        rec["var_mismatch"] = mismatched
        observed = real if self.use_reconcile else self._modeled_vars(t, error)

        new_state = self.state.copy()
        new_state.vars = observed
        new_state.sem.update(t.sem_updates)
        new_state.sem = self.domain.refresh_evidence(self.env, new_state)
        rec["reconcile_s"] = reconcile_s + time.perf_counter() - mark

        # Reverify what the observed change touched so cached statuses stay exact.
        start = time.perf_counter()
        changed_nodes = {k for k, v in observed.items() if self.state.vars.get(k) != v}
        changed_nodes |= {k for k, v in new_state.sem.items() if self.state.sem.get(k) != v}
        recheck = set(self.graph.affected(changed_nodes)) | set(affected)
        for inv_id in recheck:
            if inv_id in self.inv_by_id:
                self.status[inv_id] = verify(self.inv_by_id[inv_id], new_state, IDENTITY)
        rec["inc_post_s"] = time.perf_counter() - start

        mark = time.perf_counter()
        after_values = {i.id: concrete_values(i, real, new_state.sem) for i in self.domain.invariants}
        actually_changed = {k for k in after_values if after_values[k] != before_values[k]}
        rec["actually_changed"] = len(actually_changed)
        rec["omitted_empirical"] = sorted(actually_changed - set(affected))
        rec["post_violations"] = sorted(k for k, v in after_values.items() if v == frozenset({False}))
        rec["audit_s"] = audit_s + time.perf_counter() - mark

        self.state = new_state
        if self.use_reconcile and (mismatched or rec["env_unmodeled"]):
            rec["decision"] = ESCALATE
            rec["reconcile_failed"] = True
            self.halted = True
