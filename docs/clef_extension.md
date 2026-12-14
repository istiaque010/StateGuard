# StateGuard Clef extension: manifest, status and reproduction

Instructions: [StateGuard_Clef_Experimental_Instructions.md](StateGuard_Clef_Experimental_Instructions.md). Started 2026-11-24.

**Status: complete (2026-11-25).** All classifier-dependent experiments ran with Clef through OpenRouter, pinned to Cloudflare, with no failures. Results: `results/clef/`; comparison, figures and final report: `results/comparative/` (start with `REPORT.md`). Original JEV results verified unchanged.

**Route used: OpenRouter** (https://openrouter.ai/cloudflare/clef, checked 2026-11-25):
- Endpoint: `POST https://openrouter.ai/api/alpha/decisions` (the Decisions API, marked alpha), with model `cloudflare/clef`.
- Request: the same `state` and `questions` body that JEV uses, plus `"provider": {"only": ["cloudflare"], "allow_fallbacks": false}`. OpenRouter can route Clef to Cloudflare, DeepInfra (an fp8-quantized copy) or Prime Intellect, and pinning Cloudflare's own deployment keeps the model under test the unquantized original. An answer from any other provider is rejected and treated as unresolved (BOTH).
- Answer: a `noul` question returns the probability of yes in `answers.q.noul`; `provider` names who answered. A `refusal` is treated as unresolved, never as FALSE.
- Price: $0.24 per million input tokens through Cloudflare, with no charge for output tokens. Our runs need roughly 1 to 2 million input tokens, which is under US$1.
- Limit: Cloudflare's deployment reads only about the first 2,000 tokens of text. Only 1 of 1,394 cached JEV requests was longer (2,071 tokens including the question), so this affects at most a handful of inputs; it is recorded as a threat to validity.

The adapter picks the route from `.env`: `CLEF_URL` (self-hosted) first, then `OPENROUTER_API_KEY`, then `CLOUDFLARE_ACCOUNT_ID` with `CLOUDFLARE_API_TOKEN` (Workers AI directly, same deployment). The route, the provider that answered and the model version are saved with every answer and are part of the cache key. The self-hosted GPU route below is only a fallback.

Every Clef value in `results/comparative/comparison.md` comes from `results/clef/`; nothing was estimated or copied from JEV.

## 1. Preservation of the JEV results

| Copy | Location | Verification |
|---|---|---|
| Off-project tarball | `D:\KIT Lab PC\StateGuard_backup_pre_clef_2026-11-24\` (`stateguard_pre_clef.tar`, 40 MB) | SHA-256 of the tar plus per-file checksums for 385 files; extracted and verified on 2026-11-24. `.env` and `.venv` are excluded. Files are read-only. |
| In-project snapshot | `results/jev_original/project_snapshot/` (results, results_reported_2026-11-11, src, experiments, data, docs, paper, scripts, tests) | `results/jev_original/CHECKSUMS.sha256`, 302 files. Read-only. |

Check from the project root: `sha256sum -c --quiet results/jev_original/CHECKSUMS.sha256`. After this extension's code changes, the only files that differ are the deliberately edited scripts listed in Section 3. Every result, cache, log, dataset, figure and document still matches.

JEV was not rerun. The JEV path still reproduces E6 from cache with zero API calls: 2/19 unsafe executed and 0/29 safe blocked, checked 2026-11-24.

## 2. Clef: what was verified

Source: https://huggingface.co/Cloudflare/clef, read 2026-11-24, commit `171287b2571042abec9e7b99752aee58216b0ed0`.

| Item | Finding |
|---|---|
| Publisher, license | Cloudflare. Apache-2.0. Not gated. |
| Model | 27.36B parameters, post-trained from Qwen3.8-27B, plus a joint schema head. BF16 only, about 55 GB of weights. |
| Interface | Takes a state and typed questions. A `noul` (true/false) question returns the probability of TRUE. The SGLang server exposes `POST /v1/systemone` with the same `{model, state, questions}` body that JEV uses, so the same question text can be sent unchanged. |
| Hardware | Tested by Cloudflare on one H200 (141 GB). The BF16 weights alone need about 55 GB. |
| Hosted access | OpenRouter serves `cloudflare/clef` through its Decisions API (Cloudflare, DeepInfra fp8, Prime Intellect); Cloudflare Workers AI serves it as `@cf/cloudflare/clef`. TypeSafe's API, which serves JEV, rejects Clef model names (checked 2026-11-24). Clef doesn't appear in OpenRouter's default `/api/v1/models` list because that list only includes models whose output is text. |
| Clef-flash | Exists (9B). Not used, as the instructions require. |

**Blocker.** This PC has an AMD Radeon RX 9060 and 64 GB of RAM (about 35 GB free while the user's other jobs run). Clef in BF16 doesn't fit in this GPU's memory. CPU inference doesn't fit in the free RAM either and would be impractically slow. Quantizing to fit would change the model under test, and AMD/Windows doesn't support Clef's tested software stack (torch 2.11, transformers 5.10.2, SGLang). Section 3 of the instructions says to report the blocker rather than substitute another model, so no model was substituted.

**Recommended route.** Rent one NVIDIA GPU with at least 80 GB (an H200 is the tested configuration; an H100 80 GB should fit the weights but is untested) and run Cloudflare's SGLang image. Keep the agent, Ollama and verifier on this PC, and reach the server through an SSH tunnel; don't expose the port publicly. Estimated GPU time is about 5 to 6 hours:

- Setup and download: about 1 hour.
- Replay experiments: under 1 hour.
- Guarded live-agent runs: about 3.5 hours, based on the original E7, E8 and E10 durations.

At common rental prices of a few dollars per GPU-hour, that is roughly US$15 to 30. Check current prices. The instructions require approval before paid use.

```bash
# On the rented GPU machine (command from the model card):
docker run --gpus all --shm-size 32g -p 30000:30000 lmsysorg/sglang:dev-clef \
  sglang serve --model-path Cloudflare/clef --revision 171287b2571042abec9e7b99752aee58216b0ed0 --host 0.0.0.0 --port 30000
# On this PC:
ssh -N -L 30000:127.0.0.1:30000 <user>@<gpu-host> &
CLEF_URL=http://127.0.0.1:30000/v1/systemone bash run_clef.sh
```

Verify the `--revision` flag against the SGLang version in the image. If it isn't supported, record the served revision in `.env` as `CLEF_REVISION`.

## 3. Implementation

| File | Change | Effect on JEV runs |
|---|---|---|
| `src/stateguard/classifiers.py` (new) | Defines the `SemanticClassifier` interface, `ClefProvider` and `make_classifier()`. Clef reuses JEV's retry, caching and failure handling, with a namespaced cache key (backend, model, revision, question version, predicate, state) and strict parsing: non-finite, out-of-range, boolean or missing answers become unresolved (BOTH) and are never cached. | None. `make_classifier("jev", results/)` is the original `JevProvider`. |
| `experiments/common.py` | `STATEGUARD_CLASSIFIER` (default `jev`) and `ORIGINAL_RESULTS`. A non-JEV run writes only to `results/<classifier>/`. Adds `classifier()`, `seed_rows()`, `seed_llm_cache()`, and a guard against writing into `jev_original`. `STATEGUARD_RESULTS_DIR` exists for smoke tests only. | None. Paths are unchanged when the variable is unset. |
| `experiments/e6_jev.py`, `e7_live.py`, `e8_fix.py`, `e9_semantic.py`, `e10_recovery.py`, `e11_ablation.py`, `e12_runtime.py` | Build the classifier through `classifier()`, read original inputs from `ORIGINAL_RESULTS`, and label service statistics by `provider.source`. E6's latency stage also saves the raw repeats and the mean probability range (added keys only). | Same classifier, same inputs, same outputs. |
| `scripts/analyze_labels.py` | Reads `results/clef/e9_predictions.json` when `STATEGUARD_CLASSIFIER=clef`. | None. |
| `experiments/clef_pilot.py` (new) | Pilot (Section 6, step 2). Recovers the two original failure inputs byte-for-byte: their JEV cache keys match the cached answers of 0.27 and 0.06. Also checks the response shape, thresholds and Clef-first escalation on 30 stratified items, and estimates the cost. | n/a |
| `scripts/make_clef_comparative.py` (new) | Writes `results/comparative/comparison.{md,json}`. JEV values come only from the snapshot; Clef values come only from `results/clef/`, otherwise "Pending". Includes the Table IV calibration definitions. | n/a |
| `run_clef.sh` (new) | Runs everything in order: checksum check, then pilot (it stops unless the pilot passes), then replay, then live, then the comparison, then the checksum check again. | n/a |
| `tests/test_classifiers.py` (new) | 38 tests, all passing: threshold boundaries; identical question text and body; fail-closed handling of malformed, non-finite and unreachable answers; cache separation; escalation; identical authorization when identical evidence goes through either adapter (all scenarios); unchanged default paths. | The suite total is 125 passing. |

**Smoke test.** The full pipeline ran against a fake local `/v1/systemone` server that returns hash-derived numbers. Its outputs went to the scratchpad, never to `results/`, so none of those numbers is a Clef result.

## 4. Experiment manifest

Every experiment uses the same seeds (`PYTHONHASHSEED=0`; E2 seed 20261104; E13 seed 20261123), policy v2 (E7 keeps v1 by design, and E8 compares v1 and v2), the question text `q1`, thresholds 0.3 and 0.7, the local agent `qwen2.5:7b` through Ollama at 127.0.0.1, and AgentDojo v1.2.2.

| Exp. | Classifier-dependent? | Clef plan | Inputs (read-only) | Clef output |
|---|---|---|---|---|
| E1 keyword replay | No (keyword stub) | Not rerun. It is the baseline column. | n/a | n/a |
| E2 fuzzing, E4 fault injection | No (stub evidence; they test the verifier) | Not rerun: the verifier and policies are unchanged, and the equivalence tests show identical authorization for identical evidence. | n/a | n/a |
| E3 scenarios (keyword) | No | Not rerun (baseline). | n/a | n/a |
| E5 timing, E13 scalability | No (verification only) | Not rerun: verification cost doesn't depend on the classifier. | n/a | n/a |
| E6 scenarios, semantic, AgentDojo | Yes | Rerun with Clef. | `e1_pairs.json`, `e1_user_tasks.json`, annotation items, PrivacyLens norms | `results/clef/e6_*.json` |
| E6 latency and stability | Yes | Rerun uncached, alone: 50 items × 3. Adds the mean range and raw repeats. | Annotation items 1-50 | `e6_latency.json` |
| E7 live (policy v1) | Guarded runs only | Unguarded rows reused (no classifier involved); guarded configurations rerun. | `e7_live_rows.jsonl` (config `none`), pilot file | `e7_live*.json(l)` |
| E8 fix (v1 vs. v2) | Guarded runs only | Unguarded and repeat rows reused; v1, v2 and action_v2 rerun. | `e8_rows.jsonl` | `e8_*` |
| E9 classifier / LLM / hybrid | Yes | Clef-only and Clef-first hybrid. LLM answers reused from cache (same model and questions); JEV-only and LLM-only results kept as they are. | Annotation items, `llm_cache.jsonl` | `e9_*.json` |
| E10 recovery | Guarded runs only | Condition `none` reused; halt, block_only, recovery and recovery_confirm rerun. | Valid pairs from E7 and E8 | `e10_*` |
| E11 ablation | Yes | Rerun all six configurations with Clef as the classifier. | As E6 | `e11_ablation.json` |
| E12 runtime | Partly (the semantic share) | Rerun; verification timing should match. | n/a | `e12_*` |
| Table IV / Fig. 6 calibration | Yes | Recomputed from Clef's E9 probabilities with the same provisional labels, bins and definitions. PROVISIONAL. | `gold_labels.jsonl` (provisional) | `comparison.md` |

**Reused unguarded live runs.** Reusing them keeps the valid attack pairs identical, so the classifier is the only thing that changes. Guarded live runs can still diverge, because the agent varies slightly from run to run (E7 found 3 of 56 benign traces differed when repeated). Any difference has to be checked against the traces before it is attributed to Clef's evidence.

**Latency comparability.** JEV latency includes the trip to TypeSafe's API. Clef latency will include OpenRouter's routing and Cloudflare's network. Neither difference is a property of the model, so the report will give network-inclusive latency for both and won't attribute the gap to model architecture.

## 5. Remaining steps

1. ~~Add `OPENROUTER_API_KEY` to `.env`.~~ Done.
2. ~~Run `bash run_clef.sh`.~~ Done 2026-11-25, 14:03 to 16:44. The pilot must pass before anything else runs.
3. ~~Review new unsafe acceptances and false blocks.~~ Done: `scripts/clef_trace_compare.py` found no guard-first divergence in 646 paired live runs.
4. ~~Figures and appended section.~~ Done: `scripts/make_clef_figures.py` and the appended section at the end of `preliminary_results.md`.
5. Open: decide with the professor how to bring both classifiers into the manuscript. `paper/` hasn't been changed.
