# StateGuard: Verification Rerun

**Date:** 2026-11-11

## Short answer

We ran all three checking levels from `StateGuard_summary.md` ourselves. **Every safety result came out the same.** Only timing numbers changed, and the cause is known: other heavy jobs were running on the same computer during the rerun. One consequence matters for the paper: the H4 verdict depends on the computer's load (see "One finding to note" below).

| Level | What we did                                         | Result                                               |
| ----- | --------------------------------------------------- | ---------------------------------------------------- |
| 1     | Checked that the reported numbers match the files   | All match                                            |
| 2     | Fresh install from `requirements.txt`, ran tests    | 86 of 86 tests passed                                |
| 3     | Deleted saved agent runs, re-ran E1 to E9 from zero | Safety results same; some timings slower (see below) |

The whole Level 3 rerun took 201 minutes: 32 for E1 to E6 and 169 for E7 to E9.

## Reported vs. rerun, row by row

These are the 10 rows of the "Main results" table in `StateGuard_summary.md`.

| #   | Question                            | Reported                  | Rerun                     | Same?              |
| --- | ----------------------------------- | ------------------------- | ------------------------- | ------------------ |
| 1   | Fast check = full check?            | 0 differences             | 0 differences             | Yes                |
| 2   | Is the fast check faster?           | 71.7 -> 0.08 ms (98.5%)   | 77.6 -> 0.08 ms (98.5%)   | Yes, same %        |
| 3   | One JEV call                        | 202 ms                    | 201 ms                    | Yes                |
| 4   | Memory helps (own tests)?           | 1/19 vs. 10/19            | 1/19 vs. 10/19            | Yes                |
| 5   | Memory helps (benchmark)?           | No difference             | No difference             | Yes                |
| 6   | Real agent, old rules               | 8 of 21 attacks succeeded | 8 of 21 attacks succeeded | Yes                |
| 7   | Did the fix work?                   | 10 of 14 -> 0 of 14       | 10 of 14 -> 0 of 14       | Yes                |
| 8   | Cost of the fix                     | 2 of 27 normal tasks stop | 2 of 27 normal tasks stop | Yes                |
| 9   | JEV vs. local AI model, median time | 200 vs. 210 ms            | 200 vs. 367 ms            | No (busy computer) |
| 10  | JEV's accuracy                      | Not validated             | Not validated             | Not re-tested      |

## Experiment by experiment

| Experiment | What it tests                   | Result of the rerun                                           |
| ---------- | ------------------------------- | ------------------------------------------------------------- |
| E1         | Fast vs. full check, benchmark  | Identical decisions; only per-step milliseconds differ        |
| E2         | Random fuzz tests               | Identical                                                     |
| E3         | Own multi-step scenarios        | Identical                                                     |
| E4         | Deliberately broken rule graphs | Identical                                                     |
| E5         | Timing                          | Same percentages (within 1.2 points); milliseconds ~8% higher |
| E6         | JEV on scenarios and benchmark  | Identical decisions; JEV time 202 -> 201 ms                   |
| E7         | Live agent, old rules           | Same attack and benign results                                |
| E7 repeat  | Is the agent repeatable?        | Identical                                                     |
| E8         | Live agent, fix tested          | Same main result; 27 instead of 28 scorable pairs             |
| E9         | JEV vs. local AI model          | 2 of 300 AI answers changed; AI model much slower             |

## The four differences, explained

**1. E5 and E9 timings are slower.** During the rerun, two unrelated programs kept the processor at 100%. The computer was not idle as the instructions require. Even so, E5's percentages barely moved:

| E5 workload         | Reported | Rerun |
| ------------------- | -------- | ----- |
| All benchmark steps | 98.5%    | 98.5% |
| Workspace           | 98.9%    | 98.8% |
| Banking             | 89.6%    | 90.8% |
| State-changing only | 95.7%    | 95.7% |

The small synthetic cases moved by up to 3 points. The summary now says so.

The local AI model in E9 was hit much harder, and the Ollama server's own log confirms the model itself was slower:

| E9 per-call time (median) | Reported (idle computer) | Rerun (busy computer) |
| ------------------------- | ------------------------ | --------------------- |
| JEV (runs remotely)       | 200 ms                   | 200 ms                |
| Local AI model            | 210 ms                   | 367 ms                |

**2. E7's 6 guard crashes are gone.** In the original run, the agent once sent `amount: null` to `send_money`, which crashed the guard 6 times; each crash was counted as a block. The code was later changed to answer such calls with an explicit "stop and ask". This change is already described in `docs/preliminary_results.md`. Both versions stop the call, so the result is the same.

**3. E8 has one fewer scorable pair (27 instead of 28).** A pair can be scored only if the attack works when there is no guard. This time the AI agent's attack didn't work on one workspace pair. That pair was in the group without a named file, where neither the old nor the new rules let any attack through. The main result is unchanged, including its statistical test (p = 0.002).

**4. Two of the local AI model's 300 answers changed in E9.** With these, its provisional F1 score moves from 0.40 to 0.41. All of JEV's answers and all hybrid decisions are identical.

## One finding to note

H4 says: "Ask JEV first, and ask the AI model only when JEV is unsure." Its preset rule requires the hybrid to be **faster on average than the AI model alone**.

| Computer      | Hybrid mean (test split) | AI model mean (test split) | H4 rule       |
| ------------- | ------------------------ | -------------------------- | ------------- |
| Idle (report) | 229 ms                   | 220 ms                     | Not supported |
| Busy (rerun)  | 246 ms                   | 363 ms                     | Would pass    |

So the H4 result depends on where the AI model runs and how busy that machine is. The reported verdict ("not supported") is the one from the idle computer, as planned in advance. This observation came after the results, so it isn't a test of H4. It does mean the paper should state the hardware and load conditions for any latency comparison. It has been added to `docs/preliminary_results.md` as threat 13.

## What was not re-checked

- **Labels:** the annotation and review files were not redone. They remain provisional.
- **E5 and E9 timing on an idle computer:** these can be re-run later with nothing else running. That takes about 20 minutes.

## Where the files are

| Folder or file                 | Contents                                                 |
| ------------------------------ | -------------------------------------------------------- |
| `results/`                     | The reported results (unchanged, used by all documents)  |
| `results_reported_2026-11-11/` | A copy of `results/` taken before the rerun              |
| `results_rerun_2026-11-11/`    | Everything the rerun produced, with logs (`rerun_*.log`) |
| `requirements-lock.txt`        | Exact versions of all 77 installed packages              |
| `scripts/compare_results.py`   | Compares two results folders value by value              |

To repeat the comparison:

```bash
python -X utf8 scripts/compare_results.py results_reported_2026-11-11 results_rerun_2026-11-11
```

It prints, for each file, how many timing values and other values differ, and lists the other values.

To install the exact package versions used in the experiments:

```bash
.venv/Scripts/python.exe -m pip install -r requirements-lock.txt
```
