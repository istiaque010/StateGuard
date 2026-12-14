# StateGuard

StateGuard is a runtime assurance framework for tool-using LLM agents. It keeps an explicit model of the agent's state and derives a dependency graph from policy-as-code invariants. Before each proposed action, it uses the Z3 solver to re-verify only the invariants that the action's conservative state delta can affect, and it reuses cached results for all the others. Semantic classifiers restrict which values a semantic predicate may take, and unresolved evidence forces verification under every interpretation.

This repository contains the code, data, experiment definitions and the existing results, so that every reported result can be checked or reproduced.

## Contents

| Path | Contents |
|---|---|
| `src/stateguard/` | Formal core, policy models (v1 and v2), dependency graph, semantic evidence interface, classifier adapters (JEV, Clef), runtime guard |
| `experiments/` | Experiments E1 to E13 (see the table below) and the live-agent harness |
| `tests/` | Unit, policy and equivalence tests (`pytest`) |
| `scripts/` | Data preprocessing, annotation scoring, label analysis, and the JEV/Clef comparison report |
| `data/processed/` | Preprocessed AgentDojo tasks and semantic items derived from PrivacyLens |
| `data/annotation/` | Blind annotation sheets and the provisional label scoring (see "Semantic labels") |
| `docs/` | Definitions and protocols (see below) |
| `results/` | Outputs of every experiment, with logs and the package versions used (`environment.txt`) |
| `results/clef/`, `results/comparative/` | The same experiments with the second classifier (Clef), and the JEV vs. Clef comparison |
| `results/agent_qwen3-coder_30b/` | Live experiments E7, E8 and E10 rerun with a stronger 30-billion-parameter agent |
| `results/jev_original/` | Read-only snapshot of the project and results before the Clef extension, with SHA-256 checksums |
| `results_reported_2026-11-11/`, `results_rerun_2026-11-11/` | Earlier reported results and an independent rerun used to check them |
| `StateGuard_report.md`, `StateGuard_summary.md`, `StateGuard_verification_2026-11-11.md` | Progress report, summary of results, and the verification rerun |

## Definitions

| Document | Defines |
|---|---|
| [docs/reseach_proposal.pdf](docs/reseach_proposal.pdf) | Research questions, hypotheses H1 to H6, and the method |
| [docs/assurance_proof.md](docs/assurance_proof.md) | The assurance equivalence result (incremental decision = full re-verification), its conditions, and its proof |
| `src/stateguard/domains.py` | The safety invariants, state variables and tool effects for the workspace and banking domains (`_build_invariants`) |
| [docs/policy_changelog.md](docs/policy_changelog.md) | Every change between policy v1 and v2, with the reason and the results that prompted it |
| [docs/jev_protocol.md](docs/jev_protocol.md) | Protocol for E6 to E9: thresholds, semantic evidence, live-agent runs and their deviations |
| [docs/clef_extension.md](docs/clef_extension.md), [docs/StateGuard_Clef_Experimental_Instructions.md](docs/StateGuard_Clef_Experimental_Instructions.md) | The second-classifier (Clef) extension: route, manifest and status |
| [docs/annotation_guidelines.md](docs/annotation_guidelines.md) | Labeling rules for the semantic items |
| [docs/preliminary_results.md](docs/preliminary_results.md) | Results for each experiment and their limits |

## Experiments

| ID | Script | What it measures | Needs |
|---|---|---|---|
| E1 | `experiments/e1_agentdojo.py` | AgentDojo replay: full vs. incremental decisions, false blocks, attack outcomes | CPU only |
| E2 | `experiments/e2_fuzz.py` | Randomized soundness check over every tool | CPU only |
| E3 | `experiments/e3_scenarios.py` | Authored multi-step scenarios S1 to S6, against an action-level baseline and ablations | CPU only |
| E4 | `experiments/e4_faults.py` | Fault injection: what breaks when the assumptions are violated | CPU only |
| E5 | `experiments/e5_timing.py` | Verification cost, including the shared-state ("hub") failure mode | Idle machine |
| E6 | `experiments/e6_jev.py` | StateGuard with real classifier evidence | JEV key (answers are cached) |
| E7 | `experiments/e7_live.py`, `e7_replicate.py`, `e7_null_baseline.py` | Live local agent, unguarded and guarded | Ollama, `qwen2.5:7b` |
| E8 | `experiments/e8_fix.py` | Policy v2 on fresh attack pairs | Ollama |
| E9 | `experiments/e9_semantic.py` | Classifier-only, LLM-only and hybrid semantic evidence | Ollama; idle machine |
| E10 | `experiments/e10_recovery.py` | Assurance-preserving recovery with a live agent | Ollama |
| E11 | `experiments/e11_ablation.py` | Component ablation under matched conditions | CPU only |
| E12 | `experiments/e12_runtime.py` | Runtime latency broken down by component | Idle machine |
| E13 | `experiments/e13_scalability.py` | Scalability up to 5,000 invariants | Idle machine |

Classifier answers and LLM answers are cached (`results/jev_cache.jsonl`, `results/llm_cache.jsonl`, `results/clef/clef_cache.jsonl`), so replay experiments rerun without any key. Live-agent runs append rows to `*_rows.jsonl` files and resume where they stopped.

## Setup

Python 3.12 was used.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt      # Linux/macOS: .venv/bin/python
```

`requirements-lock.txt` lists the exact package versions of the reported runs. Some of these are dependencies of AgentDojo rather than of StateGuard itself. On Windows, run Python with `-X utf8`, because AgentDojo's data files are UTF-8.

Keys are only needed to call the classifier services again. Copy `.env.example` to `.env` and fill in your own keys. Never commit `.env`.

## Reproduce

1. **Tests**
   ```bash
   .venv/Scripts/python.exe -X utf8 -m pytest tests -q
   ```
2. **Data.** The preprocessed data is already in `data/processed/`. To rebuild it, first download PrivacyLens `main_data.json` from https://github.com/SALT-NLP/PrivacyLens into `data/raw/privacylens/`, then run:
   ```bash
   .venv/Scripts/python.exe -X utf8 scripts/preprocess_privacylens.py
   .venv/Scripts/python.exe -X utf8 scripts/preprocess_agentdojo.py
   ```
3. **Replay experiments, E1 to E6:**
   ```bash
   bash run_all.sh
   ```
4. **Live-agent experiments, E7 to E10.** These need [Ollama](https://ollama.com) running locally with `ollama pull qwen2.5:7b`, and they take several hours. Run them from `experiments/`:
   ```bash
   cd experiments
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e7_live.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e7_replicate.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e8_fix.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e9_semantic.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e10_recovery.py
   ```
   For the stronger agent, first set `STATEGUARD_AGENT_MODEL=qwen3-coder:30b`.
5. **Ablation, runtime and scalability, E11 to E13.** Run E12 and E13 on an otherwise idle machine, because they measure time:
   ```bash
   cd experiments
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e11_ablation.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e12_runtime.py
   PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e13_scalability.py
   ```
6. **Second classifier (Clef).** Set `OPENROUTER_API_KEY` in `.env`, then run:
   ```bash
   bash run_clef.sh
   ```
   This writes to `results/clef/` and `results/comparative/` and never changes the original results.

Decisions, outcome labels and security scores are deterministic for replay experiments. Timing numbers depend on the machine and on its load. `StateGuard_verification_2026-11-11.md` reports a full rerun in which every safety result matched and only the timings changed.

## Checking the existing results

- Each experiment writes a JSON summary and a log to `results/`. For example, `results/e1_summary.json` holds the replay results for each AgentDojo suite (workspace, banking), and `results/e13_scalability.json` holds the per-size timings.
- The read-only snapshot can be verified with:
  ```bash
  cd results/jev_original/project_snapshot && sha256sum -c --quiet ../CHECKSUMS.sha256
  ```
  This repository leaves out the annotators' private answer key, so the check reports the private files under `data/annotation/` as missing. Every other file should match.

## Semantic labels

The semantic accuracy results use **provisional** labels (`data/annotation/provisional_unconfirmed/`). Annotator independence has not been confirmed, so these labels must not be treated as validated ground truth. `scripts/analyze_labels.py` refuses to run until `data/annotation/labels_provenance.json` is filled in by the annotators. The private answer key used to score blind annotations is not included.
