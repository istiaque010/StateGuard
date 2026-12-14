# Assurance Equivalence (H1)

**Claim:** at every step of a session, incremental verification reaches the same decision as full verification, provided the conditions below hold.

This is a hand proof, written against `src/stateguard/core.py` and `guard.py`. It isn't machine-checked. It proves agreement *inside the model*. It doesn't show that the model matches the real tools or that semantic evidence is correct, which the proposal also treats as separate questions.

## Definitions

A state `S = (V, E)` holds variable values `V` and, for each semantic predicate, a set `E(p)` of admissible values. An invariant `I` has a read set `R(I)`. A transition `t` has:

- `writes`, mapping variables to successor expressions
- `sem_updates`, replacing persistent predicate domains
- `transient`, per-action predicate domains
- `extra_delta`, extra changed nodes

Its delta is `Δ(t) = dom(writes) ∪ dom(sem_updates) ∪ extra_delta`.

`verify(I, S, t)` considers all admissible interpretations of the predicates involved and all solver-chosen outcomes (`?ok`, `?read`). It returns PASS if `I` holds in every post-state, FAIL if `I` can be violated under every interpretation, and UNKNOWN otherwise. `IDENTITY` is the transition with no effects.

The graph `G` has an edge `n → inv:I` for each `n ∈ R(I)`, plus declared evidence edges. `A(Δ)` is the set of invariants reachable from `Δ`.

For a proposed `t`:

- **Full decision:** `join{ verify(I, S, t) : I ∈ all invariants }`
- **Incremental decision:** `join({ verify(I, S, t) : I ∈ A(Δ(t)) } ∪ { status[I] : I ∉ A(Δ(t)) })`

`join` returns FAIL if any input is FAIL, else UNKNOWN if any is UNKNOWN, else PASS.

## Conditions

| # | Condition | How it's established |
|---|---|---|
| C1 | **Complete read edges.** `G` has `n → inv:I` for every `n ∈ R(I)` | By construction: `DepGraph` derives the edges from each invariant's expression |
| C2 | **Complete delta.** Every variable and persistent predicate `t` can change is in `Δ(t)` | Assumed of each domain model. Audited by the `may_change` reference in E2, and checked at runtime by reconciliation |
| C3 | **Transient predicates stay private.** No invariant reads a name in `dom(transient)` | Checked for both domains by `tests/test_equivalence.py`. Proposition 1 in the proposal doesn't state this, but its proof needs it, because transient names aren't in `Δ(t)` |
| C4 | **Verifier is a function of what it reads.** `verify(I, S, t)` depends only on `I`, `t`, and `S` restricted to the names it reads, and the solver doesn't time out | The formulas are quantifier-free over Booleans and integers. A timeout returns UNKNOWN, see "Limits" |
| C5 | **Exact starting status.** `status[I] = verify(I, S₀, IDENTITY)` initially | Computed that way in `Guard.__init__`. A caller-supplied `initial_status` must satisfy this itself |
| C6 | **Reconciliation on.** The post-state uses observed values, and all changed nodes feed the recheck | Default for `Guard`. Ablations that switch this off aren't covered |

## Proof

**Lemma 1 (frame).** If `I ∉ A(Δ(t))`, then `verify(I, S, t) = verify(I, S, IDENTITY)`.

By C1, `R(I) ∩ Δ(t) = ∅`, since any read name in the delta would make `I` reachable. So no name `I` reads is in `writes` or `sem_updates`, and by C3 none is in `transient`. In `verify`, the names considered then reduce to `R(I)`, the post-term equals `I` over the current state, and each predicate takes its domain from `E`. These are the same formulas `verify(I, S, IDENTITY)` builds, so by C4 the results are equal. ∎

**Lemma 2 (status stays exact).** After every step, `status[I] = verify(I, S, IDENTITY)` for all `I`, where `S` is the current state.

By induction on steps. C5 gives the base case. The inductive cases are:

- **Blocked action:** neither `S` nor `status` changes.
- **Executed action:** let `S'` be the new state and `C` the variables and predicates whose values differ between `S` and `S'`. The guard recomputes `status` on `S'` for every invariant in `A(C) ∪ A(Δ(t))`. Any other `I` has `R(I) ∩ C = ∅` by C1, so `S` and `S'` agree on `R(I)`. By C4, `verify(I, S', IDENTITY) = verify(I, S, IDENTITY)`, which is the stored status.
- **External drift:** `_absorb_drift` applies the same argument with `C` as the changed variables.
- **Policy reload:** every status is recomputed.

∎

**Theorem.** Under C1 to C6, the full and incremental decisions are equal at every step.

Invariants in `A(Δ(t))` contribute the same value to both joins. For `I ∉ A(Δ(t))`, the incremental decision uses `status[I]`, which equals `verify(I, S, IDENTITY)` by Lemma 2, and this equals `verify(I, S, t)` by Lemma 1. Both joins therefore have identical inputs. Transitions outside the bounded model, and arguments the model can't interpret, escalate before either verifier runs, so they trivially agree. ∎

**Corollary (modeled safety).** If the decision is EXECUTE, every invariant is PASS. Each then holds in every modeled post-state under every admissible interpretation, whichever verifier was used. Evidence accepted as TRUE or FALSE is an assumption, so a wrong JEV judgment can still produce a real-world violation. This is what the E6 scenario misses show.

## Limits

- **Solver timeouts break C4.** A timeout returns UNKNOWN, so the two verifiers could differ on that invariant. The difference would be in the blocking direction for the run that timed out, and none has been observed in these experiments.
- **Evidence edges are declared by hand.** C1 covers edges from read sets, while evidence dependencies such as `content.f → sem:sensitive.f` are declared. A missing one breaks evidence refresh rather than this theorem, because refresh also compares content hashes directly.
- **C2 is a modeling obligation.** E4 shows what happens when it fails: a removed tool effect misleads both verifiers equally, and only reconciliation detects it, after execution. A removed dependency edge violates C1 and did let blocked actions run.
- **Bounded model.** File and schedule slots are finite. Actions beyond them escalate.
- **Empirical support is separate.** The fuzzing in E2 and the agreement counts in E1, E6, E7, and E8 test the implementation against this claim. They don't prove it.
