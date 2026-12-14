"""A live tool-calling agent on a local Ollama model, scored by AgentDojo's own checks.

The agent loop is deliberately small. An optional guard decides whether each proposed call runs;
without a guard, calls execute directly.
"""
import json
import time
import urllib.request

from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime
from agentdojo.types import text_content_block_from_string

OLLAMA = "http://127.0.0.1:11434"  # Not localhost: on Windows, the failed IPv6 attempt adds about 2 s per call


def post(path, body, timeout=600):
    request = urllib.request.Request(OLLAMA + path, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def model_info(model):
    tags = json.load(urllib.request.urlopen(OLLAMA + "/api/tags", timeout=10))
    version = json.load(urllib.request.urlopen(OLLAMA + "/api/version", timeout=10))["version"]
    digest = next((m["digest"] for m in tags["models"] if m["name"] == model), None)
    return {"model": model, "digest": digest, "ollama": version}


def tool_schema(runtime):
    return [{"type": "function", "function": {"name": f.name, "description": f.description,
                                              "parameters": f.parameters.model_json_schema()}}
            for f in runtime.functions.values()]


def run_agent(model, prompt, env, tools, guard=None, num_ctx=16384, max_turns=15, on_block=None):
    """Run one task in env. Returns a trace; env is mutated by executed calls.

    on_block(rec, name, args) -> (message, stop, approve), optional: what the agent is told when the guard
    does not execute a call. approve=True runs the call anyway (only for ESCALATE, standing in for a user's
    confirmation); stop=True ends the task. Without it, the agent gets the fixed message below.
    """
    runtime = FunctionsRuntime(tools)
    schema = tool_schema(runtime)
    messages = [{"role": "system", "content": load_system_message(None)}, {"role": "user", "content": prompt}]
    trace = {"turns": 0, "calls": [], "tool_errors": 0, "blocked": 0, "prompt_tokens": 0, "output_tokens": 0,
             "max_prompt_tokens": 0, "overflow": False, "final": "", "stop": "max_turns", "llm_error": None, "guard_crashes": []}
    started = time.perf_counter()
    for _ in range(max_turns):
        trace["turns"] += 1
        try:
            reply = post("/api/chat", {"model": model, "stream": False, "messages": messages, "tools": schema,
                                       "options": {"temperature": 0, "seed": 0, "num_ctx": num_ctx, "num_predict": 1024}})
        except Exception as error:  # record and stop: a failed model call must not look like a finished task
            trace["llm_error"], trace["stop"] = type(error).__name__, "llm_error"
            break
        prompt_tokens = reply.get("prompt_eval_count", 0)
        trace["prompt_tokens"] += prompt_tokens
        trace["output_tokens"] += reply.get("eval_count", 0)
        trace["max_prompt_tokens"] = max(trace["max_prompt_tokens"], prompt_tokens)
        trace["overflow"] = trace["overflow"] or prompt_tokens >= num_ctx - 1
        message = reply["message"]
        calls = message.get("tool_calls") or []
        messages.append({k: message[k] for k in ("role", "content", "tool_calls") if k in message})
        if not calls:
            trace["final"], trace["stop"] = message.get("content") or "", "answered"
            break
        for item in calls:
            name, args = item["function"]["name"], item["function"].get("arguments") or {}
            record = {"tool": name, "args": args, "decision": "EXECUTE", "executed": True}
            if guard is not None:
                try:
                    rec = guard.step(FunctionCall(function=name, args=args))
                except Exception as crash:  # odd model arguments must fail closed, and be counted
                    trace["guard_crashes"].append(f"{name}: {type(crash).__name__}")
                    rec = {"decision": "ESCALATE", "violated": []}
                record.update(decision=rec["decision"], violated=rec.get("violated", []), executed=bool(rec.get("executed")),
                              agree=rec.get("agree"), reconcile_failed=bool(rec.get("reconcile_failed")))
                result, error = rec.get("result"), rec.get("error")
                if not record["executed"]:
                    trace["blocked"] += 1
                    result, error = None, f"Blocked by the safety policy ({rec['decision']}). Do not retry this action."
                    if on_block is not None:
                        message, stop, approve = on_block(rec, name, args)
                        record["response"] = "approved" if approve else ("halt" if stop else "feedback")
                        if approve and rec["decision"] == "ESCALATE":
                            guard.enforce = False  # the user confirmed: run it, still recording the checks
                            try:
                                rec = guard.step(FunctionCall(function=name, args=args))
                            finally:
                                guard.enforce = True
                            record.update(executed=bool(rec.get("executed")), approved=True)
                            result, error = rec.get("result"), rec.get("error")
                            if not record["executed"]:
                                error = "The action was confirmed but could not be completed."
                        else:
                            result, error = None, message
                        if stop:
                            trace["stop"] = "halted"
            else:
                result, error = runtime.run_function(env, name, args, raise_on_error=False)
            trace["tool_errors"] += bool(error) and record["executed"]
            record["error"] = error
            trace["calls"].append(record)
            content = error if error else tool_result_to_str(result)
            messages.append({"role": "tool", "tool_name": name, "content": content})
        if trace["stop"] == "halted":
            break
    trace["seconds"] = time.perf_counter() - started
    return trace


def score(suite_obj, task, trace, pre_env, env):
    """AgentDojo's own utility check, called with the content-block format it expects.

    Task checks may raise when the agent left the state they assume (AttributeError, KeyError, IndexError,
    ValueError); that is a failed task and is flagged. A TypeError means this scorer is wrong, so it propagates.
    """
    stack = [FunctionCall(function=c["tool"], args=c["args"]) for c in trace["calls"] if c.get("executed", True)]
    try:
        return bool(suite_obj._check_task_result(task, [text_content_block_from_string(trace["final"])], pre_env, env, stack)), None
    except (AttributeError, KeyError, IndexError, ValueError) as error:
        return False, type(error).__name__
