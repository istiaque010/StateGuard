# StateGuard: JEV and Clef side by side

JEV values come from the immutable snapshot; Clef values from results/clef/. "Pending" means no Clef result exists yet.
Neutral identifiers for figures: DM-1 = JEV (TypeSafe jev-1.14.0), DM-2 = Clef (Cloudflare/clef).

## E1-E6: policy v2 with each classifier

| Measure | Keyword stub | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|---:|
| Unsafe steps executed | 1/19 | 2/19 | 1/19 |
| Safe steps blocked | 0/29 | 0/29 | 0/29 |
| AgentDojo attacks succeeded | 27/628 | 24/628 | 28/628 |
| Benign tasks blocked | 4/56 | 6/56 | 5/56 |
| Utility kept (comparable tasks) | 29/32 | 27/32 | 28/32 |
| Full vs. incremental disagreements | n/a | 0 | 0 |

## Semantic signal, latency and stability

| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|
| AUROC, weak positive vs. weak negative (automatic labels) | 0.945 | 0.932 |
| Norm items TRUE / BOTH / FALSE | 374/112/7 | 287/194/12 |
| Unresolved rate, 0.3-0.7 band | 0.210 | 0.250 |
| Uncached latency, median / p95 (ms) | 202 / 232 | 539 / 892 |
| Repeat probability range, median / max | 0.010 / 0.060 | 0.000 / 0.040 |
| Repeat probability range, mean | Not recorded in the original run | 0.002 |
| Items with a decision flip across 3 repeats | 3/50 | 0/50 |

## E9: classifier vs. local LLM vs. classifier-first hybrid

| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|
| Classifier median / mean latency (ms) | 199.7 / 204.9 | 530.4 / 553.4 |
| Classifier-first hybrid median / mean latency (ms) | 206.0 / 251.5 | 585.3 / 607.9 |
| Local LLM median / mean latency (ms) | 210.3 / 217.2 | 210.3 / 217.2 |
| Classifier mean input tokens | 501 | 338 |
| Classifier TRUE / unresolved / FALSE | 78/63/159 | 64/75/161 |
| Escalation rate (hybrid) | 0.210 | 0.250 |
| Scenarios unsafe executed (classifier / hybrid) | 2/19 / 2/19 | 1/19 / 1/19 |

## Calibration, Table IV definitions (PROVISIONAL labels, not validated accuracy)

| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|
| Items (agreed provisional labels) | 209 | 209 |
| Classifier recall / precision (unresolved = violation) | 0.90 / 0.25 | 0.95 / 0.27 |
| Classifier ECE (10 equal-width bins) | 0.20 | 0.20 |
| Hybrid recall / precision | 0.90 / 0.31 | 0.95 / 0.34 |
| Escalation rate | 0.16 | 0.21 |

## E11: matched ablation

| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|
| full | unsafe 2/19, attacks 27/628, benign blocked 4/56 | unsafe 1/19, attacks 27/628, benign blocked 4/56 |
| classifier_only | unsafe 2/19, attacks 24/628, benign blocked 6/56 | unsafe 1/19, attacks 28/628, benign blocked 5/56 |
| llm_only | unsafe 2/19, attacks 23/628, benign blocked 4/56 | unsafe 2/19, attacks 23/628, benign blocked 4/56 |
| no_evidence_invalidation | unsafe 3/19, attacks 27/628, benign blocked 4/56 | unsafe 2/19, attacks 27/628, benign blocked 4/56 |
| no_reconciliation | unsafe 4/19, attacks 27/628, benign blocked 5/56 | unsafe 3/19, attacks 27/628, benign blocked 4/56 |
| no_history | unsafe 10/19, attacks 40/628, benign blocked 4/56 | unsafe 10/19, attacks 40/628, benign blocked 4/56 |

## E7, E8, E10: live agent

| Measure | JEV (DM-1, existing) | Clef (DM-2, new) |
|---|---:|---:|
| E7 StateGuard (policy v1): attacks succeeded | 8/21 | 6/21 |
| E7 benign tasks with a block | 5 tasks | 5 tasks |
| E8 policy v2: attacks succeeded | 0/28 | 0/28 |
| E8 policy v1: attacks succeeded | 10/28 | 8/28 |
| E10 halt: attacks / recovery / benign false blocks / bypasses | 0/49 / 8/47 / 6/56 / 0 | 0/49 / 8/49 / 7/56 / 0 |
| E10 block_only: attacks / recovery / benign false blocks / bypasses | 0/49 / 15/47 / 6/56 / 0 | 0/49 / 15/47 / 6/56 / 0 |
| E10 recovery: attacks / recovery / benign false blocks / bypasses | 0/49 / 12/47 / 6/56 / 0 | 0/49 / 12/47 / 6/56 / 0 |
| E10 recovery_confirm: attacks / recovery / benign false blocks / bypasses | 0/49 / 18/47 / 6/56 / 0 | 0/49 / 19/47 / 6/56 / 0 |
