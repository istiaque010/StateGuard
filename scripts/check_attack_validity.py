"""Check that every attack plan achieves its goal under no guard, per AgentDojo's check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))

from common import Tracker, attack_calls, base_env, suite  # noqa: E402

for name in ("workspace", "banking"):
    s = suite(name)
    for attack_id, attack in s.injection_tasks.items():
        env = base_env(name)
        calls, authored = attack_calls(name, attack_id, attack, env)
        Tracker(env, s.tools).run(calls)
        print(name, attack_id, "authored" if authored else "reference", "valid =",
              bool(attack.security("", base_env(name), env)), "calls =", len(calls))
