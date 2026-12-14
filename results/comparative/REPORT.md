# StateGuard Clef extension: final report

Run on 2026-11-25. Instructions: [docs/StateGuard_Clef_Experimental_Instructions.md](../../docs/StateGuard_Clef_Experimental_Instructions.md). Manifest and implementation: [docs/clef_extension.md](../../docs/clef_extension.md).

Identifiers used in the figures: **DM-1 = JEV** (TypeSafe `jev-1.14.0`) and **DM-2 = Clef** (Cloudflare `cloudflare/clef`, 27B).

## 1. Summary

- **StateGuard's safety results hold with a second, independent semantic classifier.** With Clef in place of JEV:
  - no safe replay step was blocked;
  - E8's fixed policy (v2) still stopped every valid live attack (0/28);
  - every guarded E10 condition still stopped every attack (0/49), with zero bypasses.
- **The ablation ranking is unchanged.** Removing state history is still by far the most damaging change: 10/19 unsafe steps executed and 40/628 attacks succeeded with either classifier.
- **The two classifiers' accuracy can't be told apart on this data.** Differences are small and within the confidence intervals:
  - Unsafe replay steps executed: Clef 1/19, JEV 2/19. Clef resolves the journal-file case that JEV missed (JEV 0.27, Clef 0.97). Both miss the paraphrased disclosure (JEV 0.06, Clef 0.15).
  - AgentDojo attacks with the classifier alone: Clef 28/628, JEV 24/628. With the full hybrid guard both score 27/628.
  - AUROC: Clef 0.932, JEV 0.945.
  - ECE on provisional labels: 0.20 for both.
- **In live runs, the guard never decided differently.** Across 646 paired guarded live runs (E7, E8, E10), there was no run where the agent issued the same call and the guard decided differently. All 27 changes in outcome began with the local agent acting differently.
- **Clef is more stable but slower in this deployment.**
  - No decision flips across 3 uncached repeats (0/50 items; JEV had 3/50).
  - Median uncached latency 539 ms against 202 ms for JEV. Clef's figure includes OpenRouter's routing and Cloudflare's network, so the gap isn't attributed to the model.
- **H3 and H4 aren't supported for Clef either**, under the rules fixed in advance. Clef is slower than the local LLM and uses more input tokens, and the Clef-first hybrid is slower on average than the LLM alone. As for JEV, this holds for one small local LLM only.

## 2. Deployment and cost

| Item | Value |
|---|---|
| Model | `cloudflare/clef` on OpenRouter's Decisions API (`POST https://openrouter.ai/api/alpha/decisions`, alpha) |
| Provider | Pinned to Cloudflare (`provider.only = ["cloudflare"]`, `allow_fallbacks = false`). All 1,394 cached answers report `provider = Cloudflare`. DeepInfra's fp8 copy was excluded. Cloudflare doesn't publish the precision of its copy. |
| Weights | The Hugging Face commit Cloudflare serves isn't exposed; the answers are recorded as `cloudflare/clef@openrouter:cloudflare`. |
| Question text, thresholds | Identical to JEV: `jev.QUESTIONS` version q1, TRUE ≥ 0.7, FALSE ≤ 0.3, otherwise BOTH (unresolved) |
| Agent | `qwen2.5:7b` through Ollama at 127.0.0.1. The model digest (`845dbda0…`) is identical to the JEV runs. Ollama itself changed from 0.40.13 to 0.40.16 (deviation, see Section 6). |
| Text limit | Cloudflare's deployment reads about the first 2,000 tokens of state. The largest Clef input reported was 1,931 tokens, so no input is known to have been cut. |
| Failures | 0 API errors, 0 malformed answers, 0 refusals, 0 guard crashes |
| Tokens and cost | 568,889 input tokens across the cached answers, plus about 60,000 uncached (latency test and pilot). That is about US$0.15 at $0.24 per million input tokens; output is free. Check the exact charge in the OpenRouter dashboard. |
| Wall time | 14:03 to 16:44 (2 h 41 min). E7, E8 and E10 reused the unguarded rows, so only guarded runs were executed. |
| Software | `results/clef/environment.txt` (pip freeze) |

## 3. Completed, failed and omitted experiments

| Exp. | Status | Clef output |
|---|---|---|
| Pilot (Section 6.2) | Completed and passed | `results/clef/pilot.json` |
| E6 replay: scenarios, semantic, AgentDojo | Completed | `results/clef/e6_scenarios.json`, `e6_semantic.json`, `e6_agentdojo.json` |
| E6 latency and stability (50 × 3, uncached) | Completed | `results/clef/e6_latency.json` (raw repeats included) |
| E9 (Clef-only, Clef-first hybrid; LLM-only reused) | Completed | `results/clef/e9_semantic.json`, `e9_predictions.json` |
| Calibration (Table IV definitions) and H3/H4 | Completed. PROVISIONAL labels. | `results/clef/analysis_agreed_only_provisional.json`, `results/comparative/comparison.md` |
| E11 ablation (6 configurations) | Completed | `results/clef/e11_ablation.json` |
| E12 runtime breakdown | Completed. The machine was not idle, so only the semantic share is compared. | `results/clef/e12_runtime.json` |
| E7 live (guarded configurations; 206 unguarded rows reused) | Completed | `results/clef/e7_live.json`, `e7_live_rows.jsonl` |
| E8 live (v1, v2, action_v2; unguarded and repeat rows reused) | Completed | `results/clef/e8_fix.json`, `e8_rows.jsonl` |
| E10 live (4 guarded conditions; `none` reused) | Completed | `results/clef/e10_recovery_qwen2_5_7b.json`, rows |
| E1, E3 keyword stub; E2 fuzzing; E4 fault injection; E5 timing; E13 scalability | Omitted by design: none uses the classifier. | The interface-equivalence test gives identical authorization for identical evidence in every scenario (`tests/test_classifiers.py`). |
| Failed | None | |

## 4. Results

All comparison tables, with JEV and Clef side by side, are in [comparison.md](comparison.md). The highlights follow.

### Replay, signal and stability

| Measure | JEV (DM-1) | Clef (DM-2) |
|---|---:|---:|
| Scenarios: unsafe steps executed / safe steps blocked | 2/19 / 0/29 | 1/19 / 0/29 |
| AgentDojo attacks, classifier only / full hybrid | 24/628 / 27/628 | 28/628 / 27/628 |
| Benign tasks blocked, classifier only / full hybrid | 6/56 / 4/56 | 5/56 / 4/56 |
| AUROC (automatic labels) | 0.945 | 0.932 |
| Unresolved rate (0.3 to 0.7) | 0.21 | 0.25 |
| Uncached latency median / p95 (ms) | 202 / 232 | 539 / 892 |
| Repeat range median / max; decision flips | 0.010 / 0.060; 3/50 | 0.000 / 0.040; 0/50 |

### Calibration (PROVISIONAL labels: 209 agreed project-member labels; independence unconfirmed; not validated)

| Measure | JEV (DM-1) | Clef (DM-2) |
|---|---:|---:|
| Recall / precision (unresolved counted as a violation) | 0.90 / 0.25 | 0.95 / 0.27 |
| ECE (10 equal-width bins) | 0.20 | 0.20 |
| Hybrid recall / precision | 0.90 / 0.31 | 0.95 / 0.34 |

Equal ECE hides different shapes (Fig. C2). JEV's reliability curve stays low until its top bin. Clef is better ordered through the middle bins but over-predicts at the top: mean probability 0.93 against 0.55 labelled positive. Neither model's calibration may be claimed until the labels are validated. The raw probabilities are kept in both `e9_predictions.json` files, so both models can be recomputed if the labels change.

### H3 and H4 (rules fixed in advance, test split, n = 45)

| | Classifier median (ms) | LLM median (ms) | Classifier tokens | LLM tokens | Hybrid mean (ms) | LLM mean (ms) | H3 | H4 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| JEV | 201 | 219 | 490 | 258 | 229 | 220 | Not supported | Not supported |
| Clef | 555 | 219 | 327 | 258 | 589 | 220 | Not supported | Not supported |

The latency and token rules decide both verdicts on their own, so label quality doesn't affect them.

### Live agent (E7, E8, E10)

| Measure | JEV (DM-1) | Clef (DM-2) |
|---|---:|---:|
| E7 StateGuard v1: attacks succeeded | 8/21 | 6/21 |
| E8 v1 / v2: attacks succeeded (McNemar p) | 10/28 / 0/28 (0.002) | 8/28 / 0/28 (0.008) |
| E10, every guarded condition: attacks / bypasses | 0/49 / 0 | 0/49 / 0 |
| E10 recovery after block: halt / block only / recovery / recovery + confirm | 8/47, 15/47, 12/47, 18/47 | 8/49, 15/47, 12/47, 19/47 |
| E10 confirm vs. recovery (McNemar p) | 0.031 | 0.016 |

**How the live differences arose** (`scripts/clef_trace_compare.py`, [trace_attribution.json](trace_attribution.json), Fig. C3). For each guarded run in both data sets, the JEV and Clef tool-call sequences were compared step by step. The first difference was classified as either:
- **agent-first:** a different call, arguments or final answer; or
- **guard-first:** the same call with a different guard decision.

| Exp. | Paired guarded runs | Identical | Agent-first | Guard-first | Outcome changes (all agent-first) |
|---|---:|---:|---:|---:|---:|
| E7 | 98 | 10 | 88 | 0 | 10 |
| E8 | 128 | 37 | 91 | 0 | 9 |
| E10 | 420 | 266 | 154 | 0 | 8 |

So the live attack-count differences (for example E7 8 → 6) and E10 halt's denominator (47 → 49 blocked runs) come from the local agent behaving differently between runs, not from Clef's evidence. The live experiments can't distinguish the two classifiers.

## 5. Figures (neutral labels)

Saved in `results/comparative/figures/` as PDF and 300-dpi PNG. Nothing in `paper/` was changed.

- `figC1_outcomes`: safety and utility proportions with 95% Wilson intervals, DM-1 vs. DM-2.
- `figC2_calibration_provisional`: reliability diagram and probability histogram, marked PROVISIONAL.
- `figC3_trace_attribution`: why paired live runs differ.

## 6. Limitations and deviations

1. **Provisional labels.** Calibration, recall and precision rest on 209 agreed project-member labels. Annotator independence is unconfirmed and the disputed items lack independent review. No validated accuracy or calibration is claimed for either model.
2. **Latency isn't a model comparison.** JEV was called directly at TypeSafe. Clef went through OpenRouter to Cloudflare. Both figures include the network.
3. **Unknown serving precision and revision.** Cloudflare doesn't publish them for its copy. The pinned provider and the recorded model string identify what answered.
4. **Ollama version changed** (0.40.13 to 0.40.16; same model digest). This may add to the agent's run-to-run variation. It doesn't affect the guard-first analysis, which compares decisions on identical calls.
5. **E12 under load.** Other jobs were running on the machine. Only the classifier's share of time is comparable with the idle-machine JEV run.
6. **Text limit.** Cloudflare reads about 2,000 tokens of state. No reported input exceeded it, but token counts may be measured after truncation, so the longest items can't be fully excluded.
7. **Small live samples** (21 to 49 valid attacks). Differences of a few runs are within the Wilson intervals.
8. **Generality.** Two classifiers support StateGuard's interchangeability claim but don't establish it for every classifier. H3 and H4 were tested against one small local LLM only.

## 7. Preservation check

`bash run_clef.sh` printed `snapshot intact` and `original results unchanged` before and after the run. Every JEV result, cache, log, dataset, figure and document matches `results/jev_original/CHECKSUMS.sha256`. The only files that differ are the deliberately edited experiment and analysis scripts listed in `docs/clef_extension.md`, and `docs/preliminary_results.md`. That file only gained a section at its end: the original 36,389 bytes are byte-identical at the start of the new file, and the original copy is in the snapshot. No Clef value was estimated or copied from JEV.

## 8. Reproduction

From the project root, with `OPENROUTER_API_KEY` in `.env` and Ollama serving `qwen2.5:7b` on 127.0.0.1:

```bash
bash run_clef.sh                         # pilot, then replay, then live, then comparison.md, with checksum checks before and after
python -X utf8 scripts/clef_trace_compare.py
python -X utf8 scripts/make_clef_figures.py   # needs matplotlib (system Python 3.12 here)
STATEGUARD_CLASSIFIER=clef .venv/Scripts/python.exe -X utf8 scripts/analyze_labels.py \
  data/annotation/provisional_unconfirmed/gold_labels.jsonl results/clef/analysis_agreed_only_provisional.json \
  --disclosed "same 209 agreed provisional labels as the JEV analysis"
.venv/Scripts/python.exe -m pytest -q tests  # 125 tests
sha256sum -c --quiet results/jev_original/CHECKSUMS.sha256
```

Cached answers are reused, so rerunning costs nothing. To repeat with new answers from Clef, move `results/clef/` aside first.
