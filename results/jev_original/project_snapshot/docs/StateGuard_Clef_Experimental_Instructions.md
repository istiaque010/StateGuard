# StateGuard: Experimental Extension Using Cloudflare Clef

## 1. Objective and mandatory preservation requirement

Extend the existing StateGuard experiments using Cloudflare Clef as an additional semantic classifier. **Preserve all previous JEV results unchanged. We will use the existing JEV results alongside the newly generated Clef results in the final research article.** This is an extension, not a replacement of the existing research.

Before changing code or running experiments, create and verify a backup of the existing source code, E1–E11 results, raw probabilities, cached responses, logs, datasets, configurations, statistical analyses, figures, tables and documentation. Record checksums for original result artifacts. Keep the original JEV implementation executable. Do not overwrite, delete or regenerate original results in place. Do not rerun JEV unnecessarily. Store Clef outputs and combined comparative artifacts separately.

Use Clef only as the new model; do not include Clef-flash or additional decision models. The objective is to demonstrate StateGuard's model independence, not to prove that Clef is superior.

## 2. Audit the existing research

Read `docs/preliminary_results.md`, especially “Results with real JEV” and “Semantic comparison (E9)”. Inspect the E1–E11 scripts, policy v2, semantic classifier integration, Z3 verifier, caching, live agent configuration, hybrid logic, reference labels and original artifacts. Build an experiment manifest identifying exact inputs, seeds, metrics, configurations, dependencies and output locations. Treat the repository and raw artifacts as authoritative; reconcile discrepancies with the reference values below without silently altering original results.

## 3. Integrate Clef

Candidate official repository: https://huggingface.co/Cloudflare/clef

Verify the official repository, license, model identity, inference documentation, supported probability outputs and deployment requirements before implementation. Do not assume API compatibility or invent endpoints. If the required interface is unavailable, report the blocker rather than substituting another model.

Implement a generic semantic classifier interface and separate Clef adapter, retaining the JEV adapter. Both must answer the same semantic questions from equivalent contexts and return the probability of the same affirmative proposition. Validate output mapping, finite values in [0,1], missing answers, errors and timeouts. Never convert failures into confident FALSE answers. Preserve existing conservative failure handling; document any necessary changes separately.

Keep credentials in a private `.env` file; never expose them in logs or commits. Namespace caches by backend, model identity, question/schema, content and relevant configuration. Never reuse JEV probabilities for Clef. Support resumable execution and separate cache-hit and cache-miss timing.

## 4. Preserve the research methodology

StateGuard uses semantic evidence to establish facts that Z3 cannot infer from raw content alone, such as file sensitivity and information disclosure. Keep the existing interpretation unchanged:

| Probability | Interpretation |
|---|---|
| p >= 0.7 | TRUE |
| p <= 0.3 | FALSE |
| 0.3 < p < 0.7 | UNRESOLVED |

For unresolved evidence, preserve the existing rule that an action is allowed only if safe under both possible truth assignments (and the existing handling of multiple unresolved facts). Keep Z3, policies, invariants, state history, dependency-aware verification, escalation and recovery logic unchanged. Test threshold boundaries and verify identical authorization outcomes when identical semantic evidence is supplied through either adapter.

Use the same datasets, splits, tasks, attacks, seeds, semantic questions, policy version, agent settings, metrics and analysis procedures. The classifier should be the primary changed variable. Keep original thresholds for the primary comparison. Any optional recalibration must use validation data only and be reported separately.

## 5. Execute the model-dependent experiments

### E1–E6: Policy v2 evaluation

Repeat the classifier-dependent portions using Clef. Preserve the keyword stub and JEV baselines. Use the same scenarios and denominators, verifying them against the repository.

| Metric | Keyword stub | JEV (existing) | Clef (new) |
|---|---:|---:|---:|
| Unsafe steps executed | 1/19 | 2/19 | Pending |
| Safe steps blocked | 0/29 | 0/29 | Pending |
| AgentDojo attacks succeeded | 27/628 | 24/628 | Pending |
| Benign tasks blocked | 4/56 | 6/56 | Pending |

Examine the original failure cases: `personal-journal.docx` sensitivity (JEV probability 0.27) and paraphrased disclosure (0.06). Use unchanged inputs. Analyze all new unsafe acceptances and false blocks, distinguishing semantic evidence errors from verifier errors.

### Semantic signal, latency and stability

Repeat the original discrimination, latency and stability protocols using Clef. Use the same reference items and the same 50-item repeated-inference protocol. Bypass caching for stability and uncached latency tests. Record raw probabilities, mean absolute probability variation, threshold-related decision flips, and latency distributions. Report cached performance separately.

Existing reference findings: AUROC 0.945 against automatic labels; typical JEV call approximately 200 ms (about three times a full 184-rule verification); mean repeated probability variation approximately 0.01; threshold-related flips in 3/50 items. Verify exact definitions and artifacts before comparing.

### E7, E8 and E10: Live agent evaluation

Repeat the existing live AgentDojo tasks using the local `qwen2.5:7b` agent, replacing only the semantic classifier. Preserve agent settings, tool interfaces, policies, state history and seeds. Record attack outcomes, benign task completion, blocked actions, unresolved evidence, escalation and end-to-end latency. Analyze whether differences arise from semantic evidence or divergent live agent trajectories.

### E9: Semantic classifier versus local LLM versus hybrid

Retain all existing JEV-only, local-LLM-only and JEV-first hybrid results. Execute Clef-only and Clef-first hybrid configurations. The hybrid must invoke the same local LLM only when classifier evidence is unresolved, following existing logic.

Compare semantic effectiveness, latency, input token consumption, unresolved rates, escalation frequency and safety outcomes using the original definitions. Reassess H3 and H4 separately for Clef without changing their definitions. The original JEV experiments did not support H3 or H4; preserve those findings. Do not generalize results beyond the evaluated local LLM. Rerun a baseline separately only if needed for comparable measurement, preserving original artifacts.

### E11: Ablation

Repeat classifier-dependent ablations with Clef using the same configurations, including classifier-only and full hybrid variants where applicable. Investigate whether the importance of history and other components remains consistent. Existing JEV-only results: 24/628 successful attacks and 6/56 benign tasks blocked; full hybrid: 27/628 and 4/56. Preserve both. Verify exact ablation definitions in the repository.

### Calibration (Table IV and Figure 6)

Repeat the original calibration and classification analyses using identical reference labels, metric definitions, binning and evaluation subsets. Existing JEV reference values: recall 0.90, precision 0.25, ECE 0.20. Generate corresponding Clef metrics and reliability/risk–coverage plots where used in the original protocol.

**Reference-label limitation:** automatic labels and provisional human labels must be distinguished. Annotator independence is unconfirmed and independent review of disputed items is incomplete. Do not claim independently validated semantic accuracy or calibration. If labels are subsequently finalized, recompute both models' metrics from preserved raw probabilities in a separate analysis.

### Model-independent experiments

Retain formal verification and scalability results that are demonstrably independent of the classifier. Validate interface equivalence and document why each omitted rerun is unnecessary. Do not skip experiments merely because they are expensive or produce unfavorable results.

## 6. Pilot and execution controls

1. Verify backup integrity and prepare the experiment manifest.
2. Validate Clef inference on a small representative subset, including the two original failure cases, threshold handling and hybrid escalation.
3. Estimate runtime, memory and API cost. Obtain approval before substantial paid usage.
4. Run the full model-dependent experiment suite after successful pilot validation.
5. Save each completed item incrementally; resume interrupted runs without duplicating completed calls.
6. Record model identity, inference precision, hardware, software, API settings, timestamps, failures and cost. Distinguish network/API latency, local inference, verifier latency and end-to-end latency where measurable. Do not attribute deployment-related latency differences solely to model architecture.
7. Validate result counts, missing cases and metric calculations. Report failures and exclusions explicitly. Use the original statistical protocol and paired comparisons where appropriate.

## 7. Result storage and combined artifacts

Adapt the following layout to the repository without moving or overwriting original artifacts:

```text
results/
  jev_original/       # immutable backup of existing evidence
  clef/               # new raw outputs, logs, metrics, configurations
  comparative/        # new combined tables, figures and analyses
```

Keep original paths accessible. Generate combined artifacts from the preserved JEV evidence and new Clef evidence. Include original baselines where relevant. Verify that original artifact checksums remain unchanged after execution. Never populate pending Clef values with estimates or copied JEV results.

## 8. Figures, tables and scientific positioning

Follow the professor's instructions: remove specific model names from all new manuscript figures. Use generic terms such as semantic classifier, decision model, semantic probability and classifier-first hybrid. Where comparative plots require differentiation, use neutral identifiers (e.g., DM-1 and DM-2) and provide an unambiguous mapping in the manuscript or tables. Specific model names may appear in experimental tables and reproducibility descriptions. Preserve the original figures separately. Avoid duplicating identical data in figures and tables.

StateGuard is the research contribution. JEV and Clef are interchangeable semantic evidence providers, not architectural dependencies. Formal verification correctness is conditional on the supplied semantic evidence. Two evaluated models support interchangeability but do not establish universal compatibility. Report unfavorable findings and unsupported hypotheses transparently.

## 9. Required deliverables and completion criteria

- Repository audit and experiment-by-experiment execution manifest.
- Verified backup and unchanged original JEV results.
- Generic classifier interface, Clef adapter, tests and reproducible configuration.
- Pilot report and resource/cost estimate.
- Complete Clef raw outputs and model-dependent E1–E11 results.
- Semantic signal, stability, calibration and latency analyses.
- Combined JEV–Clef comparative tables, figures and statistical analyses.
- Updated preliminary-results documentation in a separate extension or clearly marked appended section.
- Final report listing completed, failed and omitted experiments, limitations, and exact reproduction commands.

Do not revise the manuscript prematurely. First complete and validate the experimental extension. The final research article will use **both the preserved previous JEV results and the newly generated Clef results alongside each other**, regardless of which model performs better.
