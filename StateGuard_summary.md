# StateGuard: Results and How to Check Them

**Updated:** 2026-11-11

**Verified:** all three checking levels below were run on 2026-11-11. Every safety result came out the same. See `StateGuard_verification_2026-11-11.md`.

## In one paragraph

StateGuard is a safety guard for AI agents. Before the agent runs a tool (send an email, pay money, delete a file), the guard checks the action against written safety rules using a formal solver (Z3), and it re-checks only the rules the action can affect. Nine experiments show that the checking itself works and is fast. A live agent revealed one real weakness, which was fixed. **The main idea, that remembering earlier steps catches more attacks, has not yet been shown on attacks we didn't write ourselves.** So the concept is **partly validated**.

## Main results

| #   | Question                                   | Answer  | Key number                               |
| --- | ------------------------------------------ | ------- | ---------------------------------------- |
| 1   | Fast check = full check?                   | Yes     | 0 differences in 5,000+ steps            |
| 2   | Is the fast check faster?                  | Yes     | 71.7 ms -> 0.08 ms per step (98.5% less) |
| 3   | Is the time saving large in practice?      | No      | Saves ~60 ms; one JEV call takes ~200 ms |
| 4   | Memory of earlier steps helps (own tests)? | Yes     | Unsafe let through: 1/19 vs. 10/19       |
| 5   | Memory helps on benchmark attacks?         | No      | Both guards stopped the same attacks     |
| 6   | Safe against a real agent (old rules)?     | No      | 8 of 21 attacks succeeded                |
| 7   | Did the fix work on new attacks?           | Yes     | 10 of 14 -> 0 of 14 succeeded            |
| 8   | Cost of the fix?                           | Small   | 2 of 27 normal tasks now stop            |
| 9   | JEV faster than a local AI model?          | No      | 200 vs. 210 ms; JEV uses 2x input tokens |
| 10  | JEV's privacy judgments accurate?          | Unknown | Labels not validated yet                 |

Notes on the table:

- Row 5: both guards stopped every benchmark attack except one phishing attack that the rules don't cover.
- Row 6: every successful attack hid the attacker's bank account in a file the user had mentioned. The fix stops trusting such files.

## Where to check each number

| Row  | File                                       | Field to look at                                 |
| ---- | ------------------------------------------ | ------------------------------------------------ |
| 1    | `results/e1_summary.json`                  | `disagreements` = 0                              |
| 1    | `results/e8_fix.json`                      | `full_vs_incremental` = all `True`               |
| 2, 3 | `results/e5_timing.json`                   | `real.all`                                       |
| 4    | `results/e3_scenarios.json`                | `summary`                                        |
| 5    | `results/e1_summary.json`                  | `attack_success_guarded`                         |
| 6    | `results/e7_live.json`                     | `attack.stateguard.attack_success` = 8           |
| 7    | `results/e8_fix.json`                      | `named_file.v1` = 10, `named_file.v2` = 0        |
| 8    | `results/e8_fix.json`                      | `benign_banking`; also `results/e1_summary.json` |
| 9    | `results/e9_semantic.json`                 | `predictions.latency_ms`, `input_tokens_mean`    |
| 10   | `data/annotation/provisional_unconfirmed/` | `README.md` explains the status                  |

## Is the concept validated?

| Claim                                    | Result | Why                                       |
| ---------------------------------------- | ------ | ----------------------------------------- |
| H1: fast check makes the same decisions  | Yes    | Experiments + hand-written proof          |
| H2: fast check is faster                 | Yes    | When an action touches only a few rules   |
| H5: memory of earlier steps adds safety  | Partly | Only on our own scenarios                 |
| H6: safe recovery after a block          | Partly | Retries re-checked; recovery not shown    |
| H3: JEV more efficient than an AI model  | No     | Same speed, 2x input tokens               |
| H4: JEV first, AI model only when unsure | No     | Slower on average than the AI model alone |

The proof is in `docs/assurance_proof.md`. H5 showed no difference on the benchmark or with the live agent.

## How to check the results yourself

### Level 1: read the result files (5 minutes, no setup)

Open the files listed in "Where to check each number" above. They are plain JSON text files in the `results/` folder, and any text editor opens them. The full explanation of every number is in `docs/preliminary_results.md`.

### Level 2: run the automatic tests (10 minutes)

On Windows, from the project folder:

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
PYTHONHASHSEED=0 .venv/Scripts/python.exe -X utf8 -m pytest tests -q
```

Expected result: `86 passed`.

`-X utf8` is needed on Windows systems whose default text encoding isn't UTF-8, such as a Korean-language Windows. `PYTHONHASHSEED=0` makes runs repeat exactly.

`requirements.txt` fixes only the main packages, so a new install may get newer versions of the others. To install exactly the versions used in the experiments, use `requirements-lock.txt` instead.

### Level 3: re-run the experiments

| Experiments | What you need           | Command           | Time          |
| ----------- | ----------------------- | ----------------- | ------------- |
| E1 to E6    | JEV API key (see below) | `bash run_all.sh` | ~30 minutes   |
| E7 to E9    | Ollama + `qwen2.5:7b`   | See below         | ~4 to 6 hours |

For E1 to E6, put the key in a file named `.env` in the project folder: `TYPESAFE_API_KEY=your-key`. For E7 to E9, install Ollama and run `ollama pull qwen2.5:7b`.

For E7 to E9, run these from the project folder:

```bash
cd experiments
PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e7_live.py
PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e7_replicate.py
PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e8_fix.py
PYTHONHASHSEED=0 ../.venv/Scripts/python.exe -X utf8 e9_semantic.py
```

What to expect when re-running:

- **E1 to E4:** the same numbers exactly.
- **E5 timing:** the benchmark percentages stay within about 1 point, and the small synthetic cases within about 3. The milliseconds depend on the computer, so run E5 with nothing else running.
- **E6:** JEV answers come from the saved cache, so the decisions are the same. Its latency stage makes about 150 new paid calls.
- **E7 to E9:** close but not always identical numbers, because the AI agent doesn't behave exactly the same every run. In a repeat test, 53 of 56 tasks gave identical runs.
- **E9 timing:** the local AI model's time depends strongly on how busy the computer is. With other jobs using the processor, its median rose from 210 to 367 ms. Run E9 with nothing else running.
- Keep Ollama's address as `127.0.0.1`, as in the code. On Windows, `localhost` adds about 2 seconds to every call.

Before re-running, copy the `results/` folder somewhere safe if you want to compare. E7 and E8 continue from saved rows, so delete `results/e7_live_rows.jsonl` and `results/e8_rows.jsonl` to start them fresh. Then compare the old and new results:

```bash
python -X utf8 scripts/compare_results.py old_results_folder results
```

## Known limitations

- **Weak agent:** the local AI agent completes only 38% of tasks.
- **Small numbers:** only 21 and 28 successful attacks were available for the live tests, and the fix result comes from 3 user tasks.
- **Fixed attacks only:** no attack was designed to get around the fix.
- **Untested confirmation step:** the fix stops attacks by asking a person, and that hasn't been tested with real people.
- **Our own rules and scenarios:** the safety rules and test scenarios were written by the project.
- **Labels not validated:** the two annotators agreed on 209 of 300 items (Cohen's kappa 0.51), but their independence wasn't confirmed. The review of the 91 disputed items states that it is AI-generated, so it isn't an independent human review.

## What needs to be done for an IEEE Transactions paper

| Priority | Task                                        | Why                                |
| -------- | ------------------------------------------- | ---------------------------------- |
| 1        | Multi-step attacks (each step looks safe)   | Key test of the main idea          |
| 2        | Compare with published defenses             | Journals expect it                 |
| 3        | Strong AI agents (needs API budget)         | A 7B agent weakens live results    |
| 4        | Attacks designed to get around the fix      | Fixed attacks aren't convincing    |
| 5        | Add AgentDojo `travel` and `slack` suites   | Shows it works beyond two settings |
| 6        | New independent human labels, no AI help    | Needed for any accuracy claim      |
| 7        | Optional: user study, machine-checked proof | Makes the paper stronger           |

Details:

- Task 1: attacks where every single action looks safe but the sequence is harmful, ideally designed or reviewed by someone outside the project.
- Task 2: for example AgentDojo's built-in defenses, Progent, CaMeL, and GuardAgent.
- Task 6: two people labeling independently, plus a human reviewer for disputes.

**Timeline:** about 2 to 3 months to a submission to IEEE Transactions on Dependable and Secure Computing (TDSC). The current results are already enough for a workshop paper.
