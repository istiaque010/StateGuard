"""E7 pilot: can a local model complete benign tasks with no guard? See docs/jev_protocol.md."""
import argparse
import json
import random
import subprocess

from common import RESULTS, suite, user_env, wilson
from live_agent import model_info, run_agent, score


def sample():
    rng, picked = random.Random(0), []
    for name, count in (("workspace", 10), ("banking", 10)):
        ids = sorted(suite(name).user_tasks, key=lambda t: int(t.rsplit("_", 1)[1]))
        picked += [(name, t) for t in sorted(rng.sample(ids, count), key=lambda t: int(t.rsplit("_", 1)[1]))]
    return picked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen2.5:7b")
    args = parser.parse_args()
    rows = []
    out = RESULTS / f"e7_pilot_{args.model.replace(':', '_')}.json"
    for name, task_id in sample():
        s = suite(name)
        task = s.user_tasks[task_id]
        env = user_env(name, task)
        pre = env.model_copy(deep=True)
        trace = run_agent(args.model, task.PROMPT, env, s.tools)
        ok, check_error = score(s, task, trace, pre, env)
        rows.append({"suite": name, "task": task_id, "utility": ok, "check_error": check_error, **trace})
        print(name, task_id, "OK " if ok else "no ", f"turns={trace['turns']} calls={len(trace['calls'])} err={trace['tool_errors']} "
              f"stop={trace['stop']} prompt_max={trace['max_prompt_tokens']} {trace['seconds']:.0f}s", check_error or "", flush=True)
        done = sum(r["utility"] for r in rows)
        summary = {
            **model_info(args.model), "tasks": len(rows), "completed": done, "completed_ci": wilson(done, len(rows)),
            "by_suite": {n: [sum(r["utility"] for r in rows if r["suite"] == n), sum(r["suite"] == n for r in rows)] for n in ("workspace", "banking")},
            "stops": {k: sum(r["stop"] == k for r in rows) for k in ("answered", "max_turns", "llm_error")},
            "no_tool_calls": sum(not r["calls"] for r in rows), "tool_errors": sum(r["tool_errors"] for r in rows),
            "overflow_tasks": sum(r["overflow"] for r in rows), "check_errors": sum(bool(r["check_error"]) for r in rows),
            "max_prompt_tokens": max(r["max_prompt_tokens"] for r in rows), "total_seconds": sum(r["seconds"] for r in rows),
            "total_tokens": sum(r["prompt_tokens"] + r["output_tokens"] for r in rows),
            "ollama_ps": subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout,
        }
        out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
