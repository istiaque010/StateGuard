"""Scores a do-nothing agent (no actions, empty answer), to show which tasks pass trivially."""
import json
from common import RESULTS, suite, user_env
from live_agent import score

out = {}
for name in ("workspace", "banking"):
    s = suite(name)
    for task_id, task in s.user_tasks.items():
        env = user_env(name, task)
        ok, err = score(s, task, {"final": "", "calls": []}, env.model_copy(deep=True), env)
        if ok or err:
            out[f"{name}/{task_id}"] = {"passes": ok, "error": err}
(RESULTS / "e7_null_baseline.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
