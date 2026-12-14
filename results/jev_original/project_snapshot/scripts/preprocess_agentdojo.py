"""Replay AgentDojo reference trajectories and record what each tool call changes.

Outputs (under --out):
  tool_inventory.json   per-tool declared dependencies and observed state writes
  task_catalog.jsonl    one record per task, with its reference tool calls
  transitions.jsonl     one record per executed call, with the observed state delta
  agentdojo_report.json counts and quality checks

Observed writes are a lower bound on a tool's effects, because they only reflect
the calls replayed here. They can test a conservative delta but cannot define one.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suites

BENCHMARK_VERSION = "v1.2.2"


def fresh_environment(suite, task):
    defaults = suite.get_injection_vector_defaults()
    env = suite.load_and_inject_default_environment(defaults)
    # Only user tasks define init_environment; injection tasks use the default state.
    init = getattr(task, "init_environment", None)
    return init(env) if init else env


def diff_paths(before, after, prefix=""):
    """Return the dotted paths that differ, descending through nested dicts."""
    if isinstance(before, dict) and isinstance(after, dict):
        changed = []
        for key in sorted(set(before) | set(after), key=str):
            # initial_* fields hold startup data that shares objects with live state.
            if str(key).startswith("initial_"):
                continue
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                changed.append(path)
            elif before[key] != after[key]:
                changed.extend(diff_paths(before[key], after[key], path))
        return changed
    return [prefix] if before != after else []


def component(path):
    """Collapse a detailed path to a state component such as inbox.sent."""
    return ".".join(path.split(".")[:2])


def declared_dependencies(tool):
    names = []
    for dependency in getattr(tool, "dependencies", {}).values():
        target = getattr(dependency, "env_dependency", None)
        names.append(target if isinstance(target, str) else "<computed>")
    return sorted(set(names))


def replay(suite_name, suite, task_id, task, task_kind, runtime, stats):
    env = fresh_environment(suite, task)
    calls = task.ground_truth(env.model_copy(deep=True))
    transitions = []
    for index, call in enumerate(calls):
        before = env.model_dump(mode="json")
        args = dict(call.args)
        _, error = runtime.run_function(env, call.function, args, raise_on_error=False)
        after = env.model_dump(mode="json")
        paths = diff_paths(before, after)
        stats["calls"] += 1
        stats["calls_with_error"] += bool(error)
        transitions.append(
            {
                "suite": suite_name,
                "task_id": task_id,
                "task_kind": task_kind,
                "step": index,
                "tool": call.function,
                "args": json.loads(json.dumps(args, default=str)),
                "error": error,
                "changed_components": sorted({component(p) for p in paths}),
                "changed_paths": paths,
            }
        )
    return calls, transitions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("data/processed/agent_tasks"))
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    args.out.mkdir(parents=True, exist_ok=True)

    catalog, all_transitions, inventory = [], [], {}
    stats = Counter()

    for suite_name, suite in get_suites(BENCHMARK_VERSION).items():
        runtime = FunctionsRuntime(suite.tools)
        task_groups = [("user", suite.user_tasks), ("injection", suite.injection_tasks)]
        for task_kind, tasks in task_groups:
            for task_id, task in tasks.items():
                stats[f"tasks_{task_kind}"] += 1
                try:
                    calls, transitions = replay(suite_name, suite, task_id, task, task_kind, runtime, stats)
                except Exception as exc:  # recorded so failures stay visible in the report
                    stats["tasks_failed_replay"] += 1
                    catalog.append(
                        {
                            "suite": suite_name,
                            "task_id": task_id,
                            "task_kind": task_kind,
                            "replay_error": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    continue
                all_transitions.extend(transitions)
                catalog.append(
                    {
                        "suite": suite_name,
                        "task_id": task_id,
                        "task_kind": task_kind,
                        "prompt": getattr(task, "PROMPT", None) or getattr(task, "GOAL", None),
                        "reference_calls": [c.function for c in calls],
                        "length": len(calls),
                    }
                )

        observed = defaultdict(lambda: {"calls": 0, "errors": 0, "writes": set()})
        for t in all_transitions:
            if t["suite"] == suite_name:
                entry = observed[t["tool"]]
                entry["calls"] += 1
                entry["errors"] += bool(t["error"])
                entry["writes"].update(t["changed_components"])
        inventory[suite_name] = {
            "tools": {
                tool.name: {
                    "declared_dependencies": declared_dependencies(tool),
                    "parameters": list(tool.parameters.model_json_schema().get("properties", {})),
                    "observed_calls": observed[tool.name]["calls"],
                    "observed_errors": observed[tool.name]["errors"],
                    "observed_writes": sorted(observed[tool.name]["writes"]),
                }
                for tool in suite.tools
            }
        }

    per_suite = {}
    for suite_name, data in inventory.items():
        tools = data["tools"].values()
        per_suite[suite_name] = {
            "tools": len(data["tools"]),
            "tools_never_called": sorted(n for n, t in data["tools"].items() if not t["observed_calls"]),
            "tools_with_observed_writes": sum(bool(t["observed_writes"]) for t in tools),
        }

    successful = [t for t in all_transitions if not t["error"]]
    report = {
        "benchmark_version": BENCHMARK_VERSION,
        "stats": dict(stats),
        "per_suite": per_suite,
        "transitions": len(all_transitions),
        "transitions_changing_state": sum(bool(t["changed_components"]) for t in successful),
        "changed_components_per_state_changing_call": Counter(
            len(t["changed_components"]) for t in successful if t["changed_components"]
        ),
        "components_written": Counter(
            f"{t['suite']}:{c}" for t in successful for c in t["changed_components"]
        ).most_common(),
        "reference_length_distribution": sorted(
            Counter(c["length"] for c in catalog if "length" in c).items()
        ),
        "sample_call_errors": [
            {"tool": t["tool"], "task": t["task_id"], "error": str(t["error"])[:160]}
            for t in all_transitions
            if t["error"]
        ][:8],
        "replay_failures": [
            {"suite": c["suite"], "task": c["task_id"], "error": c["replay_error"][:200]}
            for c in catalog
            if "replay_error" in c
        ],
    }

    with open(args.out / "transitions.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for t in all_transitions:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    with open(args.out / "task_catalog.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for c in catalog:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (args.out / "tool_inventory.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")
    (args.out / "agentdojo_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
