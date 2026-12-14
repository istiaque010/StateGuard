# StateGuard — IEEE Transactions Figure, Table, and Algorithm Instructions

## 1. Objective

Prepare the manuscript **StateGuard: A Hybrid Policy-as-Code Incremental Guardrail for Dynamic LLM Agents** using the research proposal as the source of the methodology and verified experimental outputs as the source of results. Target 7 figures, 7 tables, and 1 algorithm for a compact Transactions manuscript. Adjust the page budget to the selected journal's requirements.

## 2. Figures

| ID | Proposed caption | Required content | Format | Section |
|---|---|---|---|---|
| Fig. 1 | Overall StateGuard architecture | Offline verified safety envelope, online semantic evidence, confidence-aware escalation, incremental verification, execution decisions and feedback | Architecture diagram | System model / framework overview |
| Fig. 2 | Formal state dependency model | State components, permissions, obligations, tool effects, semantic predicates, safety invariants, and directed dependency relationships | Directed graph | System model |
| Fig. 3 | Dependency-aware incremental verification | State transition, conservative potential state delta, affected-invariant selection and preservation of unaffected verification status under stated assumptions | Methodology diagram | Proposed framework |
| Fig. 4 | Assurance-preserving dynamic recovery | Replanning, invalidation of outdated evidence, reassessment, re-verification, and conservative fallback | Sequence diagram | Proposed framework |
| Fig. 5 | Scalability of incremental verification | Full versus incremental verification latency and number of invariant checks across increasing policy complexity | Two-panel line plots with uncertainty intervals | Experimental results |
| Fig. 6 | Semantic confidence and escalation analysis | Reliability diagrams for available probabilistic confidence scores; risk–coverage curves; escalation operating point | Multi-panel plots | Experimental results |
| Fig. 7 | Runtime assurance latency | Component-level time breakdown and end-to-end latency distribution across configurations | Stacked bars and CDF | Experimental results |

## 3. Tables

| ID | Proposed title | Required contents | Section |
|---|---|---|---|
| Table I | Comparison with existing agent assurance approaches | AgentSpec, VeriGuard, Agent Behavioral Contracts, Agent-C, Policies on Paths, other relevant studies, and StateGuard; evidence-based feature comparison | Related work |
| Table II | Dataset and workload characteristics | Data source, scenario, number of tasks, execution transitions, policies, invariants, predicates, and evaluation split where available | Experimental methodology |
| Table III | Experimental configurations and baselines | JEV-only, LLM-only, hybrid semantic assessment, full and incremental verification; indicate which components differ and which are held constant | Experimental methodology |
| Table IV | Semantic assessment performance | Accuracy, precision, recall, macro-F1, expected calibration error (when valid), and escalation rate at the selected operating point | Experimental results |
| Table V | Formal assurance correctness | Reference and selected invariant set agreement, omission rate, incremental/full verification decision agreement, and observed invariant preservation | Experimental results |
| Table VI | End-to-end safety and recovery performance | Unsafe-action execution rate, false-blocking rate, safe task completion rate, recovery success rate; include denominators and uncertainty | Experimental results |
| Table VII | Component ablation analysis | Changes in primary metrics when each of JEV, selective escalation, incremental verification, evidence invalidation, and recovery is removed or replaced, using matched defensive evaluation conditions | Experimental results |

## 4. Related work comparison table (mandatory)

Use the following columns as a starting point; transpose the table if that improves readability in the two-column layout. Populate only from primary publications. Use supported, partially supported, not reported, or not supported, with a clear legend. Distinguish absence of evidence from demonstrated absence.

| Criterion | AgentSpec | VeriGuard | ABC | Agent-C | Policies on Paths | StateGuard |
|---|---|---|---|---|---|---|
| Runtime policy enforcement | TBD | TBD | TBD | TBD | TBD | TBD |
| Formal safety verification | TBD | TBD | TBD | TBD | TBD | TBD |
| Stateful execution modeling | TBD | TBD | TBD | TBD | TBD | TBD |
| History-aware policy evaluation | TBD | TBD | TBD | TBD | TBD | TBD |
| Dependency-aware invariant selection | TBD | TBD | TBD | TBD | TBD | TBD |
| Incremental formal verification | TBD | TBD | TBD | TBD | TBD | TBD |
| Semantic uncertainty management | TBD | TBD | TBD | TBD | TBD | TBD |
| Confidence-aware escalation | TBD | TBD | TBD | TBD | TBD | TBD |
| Assurance-preserving recovery | TBD | TBD | TBD | TBD | TBD | TBD |

After the table, add a short positioning paragraph explaining the research gap and StateGuard's distinct contribution: dependency-aware preservation of formally specified properties under changing execution states, with an explicit semantic-to-formal boundary. Do not claim novelty or superiority without evidence. Mark proposed but unimplemented features as proposed.

## 5. Algorithm

| ID | Title | Purpose | Section |
|---|---|---|---|
| Algorithm 1 | JEV-Integrated StateGuard Runtime Assurance | Present the proposal's defensive assurance procedure using its defined inputs, outputs, semantic evidence, uncertainty handling, state delta, affected invariants, formal verification, conservative decisions and reconciliation | Proposed framework |

Reuse the proposal's notation and formal assumptions. Maintain the distinction between model predictions and verified properties. Keep the pseudocode consistent with the actual implementation and proof scope.

## 6. Non-duplication rules

- Fig. 5 owns verification scalability curves. Table V owns correctness, not repeated latency or invariant-check totals.
- Fig. 6 owns calibration and risk–coverage curves. Table IV owns exact aggregate classification metrics and selected operating-point summaries; avoid repeating identical plotted values.
- Fig. 7 owns runtime latency distributions and component breakdown. Do not repeat those values in Table VI.
- Table VI owns absolute end-to-end safety and recovery metrics. Table VII reports paired ablation effects relative to the full framework, rather than reproducing Table VI.
- Figures 1–4 explain distinct aspects of the methodology; avoid repeating the full architecture inside every mechanism diagram.
- Mention important findings in prose without restating every cell or plot point.

## 7. Production and quality requirements

1. Inspect the research proposal, existing manuscript, implementation documentation and actual experiment outputs before creating final figures or tables.
2. Use only verified experimental values; never invent sample counts, results, confidence intervals, or literature comparisons. Mark missing measurements as pending and identify them in a checklist.
3. Use comparable evaluation conditions, paired comparisons where appropriate, explicit metric definitions, units, denominators, and justified uncertainty summaries. Distinguish empirical observations from formal soundness arguments.
4. Keep evaluation focused on defensive assurance in controlled, authorized workloads; do not develop exploits or autonomous offensive workflows.
5. Create publication-quality vector figures (PDF/SVG), editable source diagrams or plotting scripts, and IEEE-compatible LaTeX tables. Keep labels readable at final column width, use consistent fonts and a colorblind-friendly palette, and avoid decorative elements.
6. Use consistent notation, meaningful captions, clear arrow direction, and defined abbreviations. Place table captions above tables and figure captions below figures.
7. Number figures and tables by order of first reference, adjusting the provisional IDs if necessary. Cross-reference every item in the manuscript.
8. Check the final manuscript for duplication, unsupported claims, layout overflow, missing citations, and alignment between captions, equations, text, tables, and results.

## 8. Deliverables

| Component | Quantity |
|---|---:|
| Methodological figures | 4 |
| Experimental figures | 3 |
| Related work comparison table | 1 |
| Experimental methodology tables | 2 |
| Experimental result tables | 4 |
| Algorithm | 1 |
| **Total** | **15** |

Provide the final figure files, editable figure sources, LaTeX tables, algorithm, manuscript cross-reference updates, and a concise validation checklist. If evidence is missing, deliver a clearly labeled draft rather than presenting placeholders as published results.
