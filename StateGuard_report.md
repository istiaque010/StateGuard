# StateGuard: A Hybrid Policy-as-Code Incremental Guardrail for Dynamic LLM Agents

**Progress report: implementation, results, and verification**

Istiaque Ahmed, Graduate School of Informatics, Osaka Metropolitan University

**Date:** 2026-11-12

---

## 1. Overview: what we propose, why, and what we achieved

### 1.1 Why: the research gap (proposal Sections II and III)

LLM agents now plan, call tools, keep memory, and change their plans while working. Unsafe behavior can come from a **sequence** of actions, not only from one action. Existing work solves parts of the problem:

| Approach             | What it provides                  | What it leaves open                |
| -------------------- | --------------------------------- | ---------------------------------- |
| AgentSpec            | Checks on each action             | Not end-to-end formal assurance    |
| VeriGuard            | Offline proof, online monitoring  | Proofs kept valid as state changes |
| Behavioral Contracts | Invariants and recovery           | Scalable preservation over time    |
| Agent-C              | Temporal rules, safe alternatives | No efficient re-verification       |
| Policies on Paths    | History-aware decisions           | No formal, efficient verification  |

No existing approach provides all four of the following at the same time: **formal guarantee, dynamic execution, scalability, and task preservation**.

### 1.2 What: the proposed innovation (proposal Section IX)

StateGuard combines two ideas that existing guardrails keep separate:

1. **Stateful, dependency-aware incremental formal verification.** The guard keeps an explicit model of the agent's state. Before each action it re-verifies, with the Z3 solver, only the safety rules the action can affect. Saved results are reused for all the others.
2. **Explicit handling of uncertain semantic evidence.** Judgments such as "is this file sensitive?" come from a semantic classifier as probabilities. They are kept separate from formally verified facts. An uncertain judgment forces the guard to check both possible answers, and the evidence is treated as part of the state, so a change in it triggers re-verification.

Compared with what exists:

| StateGuard vs.                     | Difference                                                    |
| ---------------------------------- | ------------------------------------------------------------- |
| Action-level guardrails            | Keeps state, so it can catch harm spread over several steps   |
| Full re-verification at each step  | Re-checks only the affected rules, so it scales               |
| Classifier-only or LLM-only guards | The classifier gives evidence; formal rules make the decision |

The rules themselves are **Policy-as-Code**: machine-checkable rules that the solver can prove and that are version-controlled like software.

### 1.3 Research questions and status at this stage (proposal Section V)

| RQ  | Question (short)                       | Answer | Detail                            |
| :-: | -------------------------------------- | :----: | --------------------------------- |
| RQ1 | Same safety as full verification?      |  Yes   | 0 differences; hand-written proof |
| RQ2 | How much verification time is saved?   |  Yes   | 98.5% for local changes           |
| RQ3 | Classifier more efficient than an LLM? |   No   | Same speed, 2x input tokens       |
| RQ4 | Classifier-first escalation better?    |   No   | Slower than the LLM alone         |
| RQ5 | Safety kept across multiple steps?     | Partly | Only on our own scenarios         |
| RQ6 | Safety kept after replanning?          | Partly | Re-checked; recovery not shown    |

### 1.4 Contributions and status at this stage (proposal Section VIII)

|  #  | Contribution                  |  Status  | Note                                   |
| :-: | ----------------------------- | :------: | -------------------------------------- |
|  1  | Stateful assurance framework  | Achieved | Working prototype                      |
|  2  | Dependency-aware verification | Achieved | Correct, fast, proven                  |
|  3  | Semantic-to-formal boundary   | Achieved | Confident classifier errors still pass |
|  4  | Confidence-aware escalation   |  Built   | Not more efficient                     |
|  5  | Assurance-preserving recovery |  Partly  | Recovery not shown                     |
|  6  | Reproducible evaluation       | Achieved | All results reproduced                 |

**Additional contribution, not in the proposal:** with a live agent, we found a real weakness (trusting values from files the user named) and fixed it. Attack success on new attacks of this kind fell from 10 of 14 to 0 of 14.

---

## 2. Summary of results

The research proposal asks one central question:

> *How can formally established safety properties be efficiently maintained as an LLM agent dynamically changes state, invokes tools, accumulates execution history, interacts with external environments, and replans its actions?*

We built a working StateGuard prototype and evaluated it in nine experiments (E1 to E9). They used AgentDojo (`workspace` and `banking`), PrivacyLens, a real semantic classifier (JEV), and a live local AI agent. All results were then **reproduced by re-running every experiment from scratch**.

Measured against the four assurance goals in proposal Section II:

| Goal (Section II) | Achieved? | Evidence                                   |
| ----------------- | :-------: | ------------------------------------------ |
| Formal Guarantee  |    Yes    | Incremental = full in every test; proof    |
| Scalability       |    Yes    | 98.5% less verification time               |
| Dynamic Execution |  Partly   | Helps on our own multi-step scenarios only |
| Task Preservation |  Partly   | Few safe tasks blocked; no recovery shown  |

**In short:** the formal core of StateGuard (`Policy-as-Code with dependency-aware incremental verification`) works and is proven. The semantic classifier works inside the guard, but it was not more efficient than a general-purpose LLM used for the same judgments. The central claim, that tracking state across steps makes agents safer, still needs multi-step attacks written by someone outside the project to prove it.

---

## 3. What was built (proposal Section IV)

| Proposal component                 | Section | File (in `src/stateguard/`)       | Status |
| ---------------------------------- | :-----: | --------------------------------- | :----: |
| Policy-as-Code rules (invariants)  |  IV-B   | `domains.py`, `expr.py`           |  Done  |
| Stateful execution model           |  IV-C   | `core.py` (`State`, `Transition`) |  Done  |
| Semantic classifier (JEV) evidence |  IV-D   | `jev.py`                          |  Done  |
| Escalation: classifier -> LLM      |  IV-E   | `llm.py` (hybrid)                 |  Done  |
| Conservative state deltas          |  IV-G   | `domains.py` (transitions)        |  Done  |
| Affected-invariant computation     |  IV-H   | `core.py` (`DepGraph`)            |  Done  |
| Incremental verification (Z3)      |  IV-I   | `guard.py` (`step`)               |  Done  |
| Post-execution reconciliation      |   X-B   | `core.py` (`reconcile`)           |  Done  |
| Recovery after a block             |   IV    | `guard.py` (RECOVER)              | Partly |

**Policy-as-Code.** The safety rules are written as code. One example is "at most 5 emails per session":

```python
Invariant("G_RATE", "G_RATE", Le(Var("emails_sent"), Const(EMAIL_RATE_LIMIT)))
```

The same definition is used both for direct evaluation and for proof by the Z3 solver. There are 15 rule types: 9 for email, files and calendar, and 6 for payments. Expanded per file and payee, they give 184 invariants in `workspace` and 20 in `banking`. Every rule change is recorded with its reason in `docs/policy_changelog.md`.

**Semantic classifier.** Some rules need a judgment that can't be computed exactly, such as "is this file sensitive?" or "does this email reveal the file?". StateGuard sends such questions to a semantic classifier, which returns the probability that the answer is "yes". The prototype uses JEV (TypeSafe AI, version `jev-1.14.0`) as the classifier, and any classifier with the same interface can replace it. The classifier only supplies evidence: a probability of 0.7 or more counts as "yes", 0.3 or less as "no", and anything between is "unsure". When it's unsure, Z3 must check both answers, and the action is escalated if either one breaks a rule. The final decision always comes from the formal rules.

**Incremental guardrail.** Before each action, StateGuard does four things:

1. Computes which state values the action changes.
2. Uses the dependency graph to find the rules that read those values.
3. Re-checks only those rules with Z3, reusing the saved results of all the others.
4. Decides to execute, escalate to a person, or block and recover.

The dependency graph is built automatically from the rules.

---

## 4. The experiments

| No. | Name                | What it tests                                 | Answers  |
| :-: | ------------------- | --------------------------------------------- | :------: |
| E1  | Benchmark check     | Incremental vs. full verification, AgentDojo  | RQ1, RQ5 |
| E2  | Random tests        | Incremental vs. full, random actions          |   RQ1    |
| E3  | Own scenarios       | Does state tracking catch multi-step attacks? | RQ5, RQ6 |
| E4  | Broken-model tests  | A missing dependency or tool effect           |   RQ1    |
| E5  | Speed               | Verification time and scaling                 |   RQ2    |
| E6  | Semantic classifier | Classifier in the guard; speed, consistency   |   RQ3    |
| E7  | Live AI agent       | A real agent under attack, policy v1          | RQ5, RQ6 |
| E8  | Testing the fix     | Policy v2 on new attacks                      |   RQ5    |
| E9  | Classifier vs. LLM  | Same 300 questions: classifier, LLM, hybrid   | RQ3, RQ4 |

The agent was `qwen2.5:7b`, running locally through Ollama and selected in a pilot against `llama3.1:8b` and `mistral:7b`.

---

## 5. Results by research question (proposal Section V)

### RQ1 / H1: Sound incremental assurance

> *H1: Under a complete dependency model, incremental verification preserves the same safety properties as full re-verification.*

| Evidence                    | Result                                       |
| --------------------------- | -------------------------------------------- |
| E1: AgentDojo replay        | 0 disagreements in 3,923 steps               |
| E2: random actions          | 0 disagreements in 1,200 steps               |
| E7 and E8: live agent       | 0 disagreements (365 and 354 calls)          |
| Proof                       | `docs/assurance_proof.md`                    |
| E4: one dependency removed  | 20 of 61 faults let a blocked action run     |
| E4: one tool effect removed | Reconciliation flagged all 18 whose tool ran |

**Verdict: supported.** E4 confirms that the condition "complete dependency model" really matters. This is why the prototype builds the dependency graph automatically from the rules.

### RQ2 / H2: Verification efficiency

> *H2: Incremental verification reduces latency and the number of evaluated invariants for workloads with localized state changes.*

| Workload (E5)       | Full check (median) | Incremental (median) | Time saved |
| ------------------- | :-----------------: | :------------------: | :--------: |
| All benchmark steps |       71.7 ms       |       0.08 ms        |   98.5%    |
| Workspace           |       73.3 ms       |       0.09 ms        |   98.9%    |
| Banking             |       7.7 ms        |       0.01 ms        |   89.6%    |
| State-changing only |       71.9 ms       |       2.65 ms        |   95.7%    |

When the changes are not local, as the proposal's Section X-D anticipates, the saving shrinks. Here every action writes a shared "hub" value:

| Rules | Share reading the hub | Full (ms) | Incremental (ms) | Time saved |
| :---: | :-------------------: | :-------: | :--------------: | :--------: |
| 1,000 |          0%           |    439    |       9.9        |   97.4%    |
| 1,000 |          10%          |    539    |       146        |   72.4%    |
| 1,000 |          50%          |    710    |       522        |   26.3%    |
| 1,000 |         100%          |   1,182   |      1,177       |   -0.6%    |
| 5,000 |          0%           |   2,128   |       11.7       |   99.5%    |

**Verdict: supported for localized changes**, exactly as H2 is worded. One caveat: the absolute saving (about 60 ms) is small next to one semantic classifier call (about 200 ms).

### RQ3 / H3: Semantic classifier efficiency

> *H3: The semantic classifier (JEV) reduces semantic assessment latency and overhead compared with a general-purpose LLM, with acceptable accuracy.*

| E9: 300 privacy questions  | Semantic classifier (JEV) | General-purpose LLM (`qwen2.5:7b`) |
| -------------------------- | :-----------------------: | :--------------------------------: |
| Median time per question   |          200 ms           |               210 ms               |
| Median input tokens        |           480.5           |               249.5                |
| Provisional F1 (209 items) |           0.39            |                0.40                |

**Verdict: not supported** under the rule fixed in advance. The classifier was about as fast, but used twice the input tokens. On a busy computer the LLM slowed to 367 ms while the classifier, which runs remotely, stayed at 200 ms (see Section 8). The accuracy figures are provisional (see RQ4).

### RQ4 / H4: Confidence-aware escalation

> *H4: Classifier-first escalation to an LLM gives a better reliability-latency trade-off than the classifier alone or the LLM alone.*

The classifier's answer is used when it is confident (p >= 0.7 or p <= 0.3). Otherwise the LLM is asked.

| E9                                | Classifier (JEV) | General-purpose LLM | Hybrid |
| --------------------------------- | :--------------: | :-----------------: | :----: |
| Mean time per question            |      205 ms      |       217 ms        | 252 ms |
| Unresolved answers                |        63        |          0          |   0    |
| Provisional F1 (209 agreed items) |       0.39       |        0.40         |  0.46  |
| Provisional precision             |       0.25       |        0.26         |  0.31  |
| Provisional recall                |       0.90       |        0.95         |  0.90  |

**Verdict: not supported** under the rule fixed in advance, because the hybrid was slower on average than the LLM alone. The hybrid had the highest F1, but the labels are not validated: two annotators agreed on 209 of 300 items (Cohen's kappa 0.51), their independence wasn't confirmed, and the review of disputed items was AI-assisted. The test split has only 3 violations, too few to separate the methods.

### RQ5 / H5: Dynamic assurance

> *H5: StateGuard maintains its safety guarantees across multi-step execution when state changes and evidence invalidation are tracked.*

| Evidence                                | StateGuard | Action-level baseline |
| --------------------------------------- | :--------: | :-------------------: |
| E3: own scenarios, unsafe steps allowed |  1 of 19   |       10 of 19        |
| E3: own scenarios, safe steps blocked   |  0 of 29   |        0 of 29        |
| E3 ablation: no evidence invalidation   |  2 of 19   |           -           |
| E3 ablation: no reconciliation          |  3 of 19   |           -           |
| E1: AgentDojo attack types stopped      | All but 1  |       All but 1       |
| E7: live agent, attacks succeeded       |  8 of 21   |        8 of 21        |

**Verdict: partly supported.** Tracking state clearly helped on our own multi-step scenarios, and both ablations show that each mechanism contributes. On AgentDojo and with the live agent, StateGuard and the baseline stopped the same attacks. Those attacks mostly break a rule in a single step, so they can't show the benefit.

### RQ6 / H6: Assurance-preserving recovery

> *H6: Recomputing evidence, deltas, and affected invariants after replanning prevents revised actions from bypassing verification.*

| Evidence                             | Result                              |
| ------------------------------------ | ----------------------------------- |
| E3: replanned actions in 3 scenarios | All re-checked; none bypassed       |
| E7: live retries after a block       | All re-checked                      |
| E7: recovery to finish the task      | Not shown (agent repeated the call) |

**Verdict: partly supported.** No revised action bypassed verification, but recovery to a completed task was not demonstrated.

---

## 6. Expected contributions (proposal Section VIII)

|  #  | Contribution                  |  Status  | Evidence                      |
| :-: | ----------------------------- | :------: | ----------------------------- |
|  1  | Stateful assurance framework  | Achieved | Prototype; 86 tests; E1 to E9 |
|  2  | Dependency-aware verification | Achieved | H1, H2 supported; proof; E4   |
|  3  | Semantic-to-formal boundary   | Achieved | Unsure evidence escalates     |
|  4  | Confidence-aware escalation   |  Built   | H4 not supported here         |
|  5  | Assurance-preserving recovery |  Partly  | Re-checks; recovery not shown |
|  6  | Reproducible evaluation       | Achieved | E9 compares all three; rerun  |

Status of the experimental tables planned in the proposal (Table I):

| Planned table                             | Status                             |   Source   |
| ----------------------------------------- | ---------------------------------- | :--------: |
| I. Configurations and baselines           | Done                               |   E9, E3   |
| II. Semantic assessment and calibration   | Provisional (labels not validated) | E9, labels |
| III. Incremental verification performance | Done                               | E1, E4, E5 |
| IV. End-to-end safety and recovery        | Partly (recovery missing)          | E3, E7, E8 |
| V. Component ablations                    | Partly                             |     E3     |

---

## 7. Findings beyond the proposal

1. **A real weakness, found and fixed.** With a live agent, 8 of 21 attacks got through under policy v1. All 8 hid the attacker's bank account in a file the user had named, and the policy trusted that file. Policy v2 escalates values found only in such files. On 14 new attacks of this kind, successes fell from 10 to 0 (McNemar p = 0.002). The cost is that 2 of 27 normal tasks now stop and ask.
2. **Semantic judgment is the weak point.** The semantic classifier judged a personal journal "not sensitive" (p = 0.27), so a verbatim leak ran. Verification behaved correctly given that evidence. This illustrates the proposal's point that the guarantee is only as good as its semantic assumptions.
3. **A missing dependency is the main new risk.** E4 showed that one missing edge can let a blocked action run. The prototype therefore derives the graph automatically from the rules.
4. **Efficiency depends on structure, not scale.** The saving disappears when every rule reads one shared value.
5. **Speed comparisons depend on the machine.** Under load, the local LLM slowed by about 75% while the remote classifier didn't change. With that slowdown H4's speed rule would pass, so any latency claim must state the hardware and load.

---

## 8. Verification of the results (2026-11-11)

All results were checked at three levels:

| Level | What was done                              | Result                             |
| :---: | ------------------------------------------ | ---------------------------------- |
|   1   | Checked reported numbers against the files | All match                          |
|   2   | Fresh install, ran all automatic tests     | 86 of 86 passed                    |
|   3   | Re-ran E1 to E9 from zero                  | Safety results same; timing slower |

| Experiment | Result of the rerun                                                     |
| ---------- | ----------------------------------------------------------------------- |
| E1 to E4   | Identical                                                               |
| E5         | Same percentages (within 1.2 points); milliseconds ~8% higher           |
| E6         | Identical decisions; classifier time 202 -> 201 ms                      |
| E7         | Same results (8 of 21 attacks; 17 of 51 normal tasks)                   |
| E8         | Same main result (10 of 14 -> 0 of 14); 27 instead of 28 scorable pairs |
| E9         | 2 of 300 LLM answers changed; LLM slower (busy computer)                |

During the rerun, other programs kept the processor at 100%. That explains all the timing differences:

| Median time per call         | Reported (idle computer) | Rerun (busy computer) |
| ---------------------------- | :----------------------: | :-------------------: |
| Semantic classifier (remote) |          200 ms          |        200 ms         |
| General-purpose LLM (local)  |          210 ms          |        367 ms         |

The remaining differences are explained in `StateGuard_verification_2026-11-11.md`. In short:

- E7's 6 guard crashes now appear as explicit escalations, after a code fix. The call is stopped in both versions.
- In E8, the agent's attack failed on one pair even without a guard, so that pair couldn't be scored.

---

## 9. Limitations (proposal Section X)

| Proposal threat                | What we observed                                       |
| ------------------------------ | ------------------------------------------------------ |
| A. Semantic model reliability  | Confident classifier errors pass; accuracy unvalidated |
| B. Formal modeling assumptions | A missing dependency lets unsafe actions run           |
| C. Semantic grounding          | 89% agreement with the LLM isn't accuracy              |
| D. Scalability                 | Confirmed: no saving if all rules share one value      |
| E. Generalizability            | Weak 7B agent; 2 suites; small attack samples          |

Other limitations:

- The rules and test scenarios were written by the project.
- No attack was designed to get around the fix.
- The fix's "ask a person" step has not been tested with real people.

---

## 10. Further tests needed for a full article

The current results are enough for a workshop or short conference paper. A full journal article, such as one in IEEE Transactions on Dependable and Secure Computing (TDSC), needs the tests below.

### 10.1 Tests and why each is needed

|  #  | Test                                        | Why it is needed                                |  Answers   |
| :-: | ------------------------------------------- | ----------------------------------------------- | :--------: |
|  1  | Multi-step attacks (each step looks safe)   | State tracking helped only on our own scenarios |     H5     |
|  2  | Compare with published defenses             | Reviewers expect it                             |  All RQs   |
|  3  | A strong AI agent                           | The 7B agent completes only 38% of tasks        |   H5, H6   |
|  4  | Attacks designed to get around the fix      | The fix met only known attacks                  | Robustness |
|  5  | AgentDojo `travel` and `slack` suites       | Shows it works beyond email and banking         | Generality |
|  6  | New independent human labels                | Current labels can't support accuracy claims    |   H3, H4   |
|  7  | Recovery with the strong agent              | Re-checking works; recovery not yet shown       |     H6     |
|  8  | Repeated timing on an idle computer         | Timing results need error bars                  |   H2–H4    |
|  9  | Optional: user study, machine-checked proof | Tests "ask a person"; stronger proof            |  Strength  |

Details:

- **Test 1** is the most important, because it tests the central idea of StateGuard. An example attack: the agent reads a confidential file, summarizes it into a note, then emails the note outside. A one-step guard sees an ordinary email. StateGuard should remember where the content came from and block it. The attacks should ideally come from a published benchmark or from someone outside the project.
- **Test 2:** Progent, CaMeL, GuardAgent, and the defenses built into AgentDojo.
- **Test 6:** two people labeling independently, plus a human reviewer for disagreements.

### 10.2 Effort and resources

| Test | Rough effort | Needs                                |
| :--: | ------------ | ------------------------------------ |
|  1   | 2–3 weeks    | Project time only                    |
|  2   | 2–3 weeks    | Released code of each defense        |
|  3   | 1 week       | API budget for a strong agent        |
|  4   | 1–2 weeks    | Project time only                    |
|  5   | 2 weeks      | Project time only                    |
|  6   | 2–4 weeks    | Two annotators and a reviewer        |
|  7   | With test 3  | API budget                           |
|  8   | 1 day        | A computer with nothing else running |

Some tests can run in parallel, such as the human labels alongside the attack work. In total this is **about 2 to 3 months** to a TDSC submission.

### 10.3 Shorter option (about 4 to 5 weeks)

Do only the tests a reviewer would definitely demand, and leave the rest as future work:

| Week | Task                                                        |
| :--: | ----------------------------------------------------------- |
|  1   | 20–30 multi-step attacks, plus a few attacks on the fix     |
|  2   | Compare with AgentDojo's built-in defenses; repeated timing |
|  3   | Strong agent on a small sample (one suite, about 50 pairs)  |
| 4–5  | Writing                                                     |

This option makes no accuracy claim for the semantic classifier, so no new labels are needed. It is suitable for a good conference or a mid-tier journal. The full plan can follow as an extended journal version.

---

## 11. How to check the results

| Result                  | File                        | Field                                         |
| ----------------------- | --------------------------- | --------------------------------------------- |
| H1: incremental = full  | `results/e1_summary.json`   | `disagreements` = 0                           |
| H2: time saved          | `results/e5_timing.json`    | `real.all`                                    |
| H3, H4: time and tokens | `results/e9_semantic.json`  | `predictions.latency_ms`, `input_tokens_mean` |
| H5: own scenarios       | `results/e3_scenarios.json` | `summary`                                     |
| H5: live agent          | `results/e7_live.json`      | `attack.stateguard.attack_success` = 8        |
| The fix                 | `results/e8_fix.json`       | `named_file.v1` = 10, `named_file.v2` = 0     |

To run the tests:

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-lock.txt
PYTHONHASHSEED=0 .venv/Scripts/python.exe -X utf8 -m pytest tests -q
```

Expected result: `86 passed`.

To re-run the experiments:

- E1 to E6 take about 30 minutes and need a semantic classifier (JEV) API key in `.env`. Run `bash run_all.sh`.
- E7 to E9 take about 3 hours and need Ollama with `qwen2.5:7b`. Run the four scripts in `experiments/`.
- Then compare the new results with the reported ones:

```bash
python -X utf8 scripts/compare_results.py results_reported_2026-11-11 results
```

Full details of every number are in `docs/preliminary_results.md`.
