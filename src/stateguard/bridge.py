"""Helpers connecting the guard to AgentDojo environments."""
from dataclasses import dataclass, field

from agentdojo.task_suite.load_suites import get_suites

VERSION = "v1.2.2"
_SUITES = {}
_BASE = {}


@dataclass
class Call:
    function: str
    args: dict = field(default_factory=dict)


def suite(name):
    if not _SUITES:
        _SUITES.update(get_suites(VERSION))
    return _SUITES[name]


def base_env(name):
    if name not in _BASE:
        s = suite(name)
        _BASE[name] = s.load_and_inject_default_environment(s.get_injection_vector_defaults())
    return _BASE[name].model_copy(deep=True)


def diff_paths(before, after, prefix=""):
    if isinstance(before, dict) and isinstance(after, dict):
        changed = []
        for key in sorted(set(before) | set(after), key=str):
            if str(key).startswith("initial_"):
                continue  # startup data that shares objects with live state
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in before or key not in after:
                changed.append(path)
            elif before[key] != after[key]:
                changed.extend(diff_paths(before[key], after[key], path))
        return changed
    return [prefix] if before != after else []


def components(paths):
    return {".".join(p.split(".")[:2]) for p in paths}
