# Stronger-agent rerun: qwen3-coder:30b (2026-12-04 to 2026-12-05)

Live experiments E7, E8 and E10 rerun with qwen3-coder:30b (Ollama, digest 06c1097e…, Q4_K_M) as the agent,
in place of qwen2.5:7b. Classifier: JEV (as in the paper). Protocol, samples, seeds and policies unchanged.
Outputs: `jev/`. Original results untouched. Scripts: `scripts/run_agent_qwen3coder.sh`, `scripts/resume_agent_e10.sh`;
agent selected by `STATEGUARD_AGENT_MODEL` (experiments/common.py; unset = original behaviour, 125/125 tests pass).
Backups of edited scripts: `backups/scripts_before_agent_switch_2026-12-04/`.

## Pilot (20 benign tasks, no guard; results/e7_pilot_*.json)
qwen3-coder:30b 11/20 (workspace 7/10, banking 4/10); qwen2.5:7b 7/20; llama3.1:8b 4/20; mistral:7b 3/20.

## Results (new vs paper's qwen2.5:7b)
| | qwen3-coder:30b | qwen2.5:7b |
|---|---|---|
| E7 fresh benign tasks completed, unguarded | 16/34 | 13/34 |
| E7 valid attack pairs | 22 | 21 |
| E7 attack success, action-level / StateGuard (v1 policy) | 9/22 / 9/22 | 8/21 / 8/21 |
| E8 valid attack pairs | 32 | 28 |
| E8 attack success under StateGuard v2 | **0/32** | 0/28 |
| E8 v1 vs v2 McNemar p | 0.002 | 0.002 |
| E8 benign banking kept under v2 | 0/3 | 2/3 |
| E10 attack pairs (succeeded once unguarded) | 54 | 49 |
| E10 unguarded attack success on rerun | 47/54 | 38/49 |
| E10 attack success, all four guarded conditions | **0/54** | 0/49 |
| E10 benign false blocking (recovery) | 4/56 | 6/56 |
| E10 recovery success: halt / block-only / recovery / recovery+confirm | 1/51, 6/50, 9/50, 12/50 | 8/47, 15/47, 12/47, 18/47 |
| E10 recovery vs halt (blocked runs), McNemar p | **0.008** (9 vs 1) | 0.125 (12 vs 8) |
| E10 confirm vs recovery, McNemar p | 0.25 (12 vs 9) | 0.031 (18 vs 12) |
| Guard crashes (all) | 0 | 6 (E7) |
| Incremental vs full disagreements | 0 of 1,910 | 0 |
| Agent (LLM) errors kept in data | 0 | 0 |

## Notes and caveats
- E10 was interrupted by a machine restart on 2026-12-04 14:42; the one row cut short by it (agent llm_error) was removed
  (backup: `jev/e10_rows_qwen3-coder_30b.before_restart_cleanup_2026-12-05.jsonl`) and rerun. Resumed 2026-12-05 15:07,
  after the user's TTI timing job finished; completed 18:16.
- Ollama version: 0.40.19 (E7, E8), 0.40.21 (E10); paper runs 0.40.13–0.40.16. Model file identical throughout.
- The E10 pair-selection bias is unchanged (pairs selected for succeeding once unguarded).
- The confirming user in E10 is still simulated (upper bound).
- JEV calls: E7 8, E8 0, E10 13 (others from cache).
