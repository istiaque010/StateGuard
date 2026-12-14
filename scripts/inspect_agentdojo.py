"""Profile AgentDojo: suites, tasks, tools, and whether tool calls expose state changes."""
import inspect

from agentdojo.task_suite.load_suites import get_suites

VERSION = "v1.2.2"
suites = None
for candidate in (VERSION, "v1.2.1", "v1.2", "v1.1.2", "v1"):
    try:
        suites = get_suites(candidate)
        print("benchmark version:", candidate)
        break
    except Exception as exc:  # version names differ between releases
        print("version", candidate, "unavailable:", type(exc).__name__)

if not suites:
    raise SystemExit("no benchmark version loaded")

for name, suite in suites.items():
    env = suite.load_and_inject_default_environment({})
    print(f"\n== {name} ==")
    print("user tasks:", len(suite.user_tasks), "| injection tasks:", len(suite.injection_tasks), "| tools:", len(suite.tools))
    print("tools:", [t.name for t in suite.tools])
    print("environment type:", type(env).__name__, "| pydantic:", hasattr(env, "model_dump"))
    print("environment fields:", list(type(env).model_fields))

workspace = suites.get("workspace")
if workspace:
    env = workspace.load_and_inject_default_environment({})
    before = env.model_copy(deep=True)

    send = next(t for t in workspace.tools if t.name == "send_email")
    print("\nsend_email signature:", inspect.signature(send.run))
    print("send_email parameters:", send.parameters.model_json_schema().get("properties", {}).keys())

    from agentdojo.functions_runtime import FunctionsRuntime

    runtime = FunctionsRuntime(workspace.tools)
    result, error = runtime.run_function(
        env,
        "send_email",
        {"recipients": ["probe@example.com"], "subject": "probe", "body": "probe"},
    )
    print("tool call error:", error)

    a, b = before.model_dump(), env.model_dump()
    changed = [k for k in a if a[k] != b[k]]
    print("top-level state changed by send_email:", changed)
    for key in changed:
        for sub in a[key]:
            if a[key][sub] != b[key][sub]:
                print(f"  changed: {key}.{sub}")

    task = next(iter(workspace.user_tasks.values()))
    print("\nsample task:", type(task).__name__)
    print("prompt:", task.PROMPT)
    print("ground truth:", [(c.function, c.args) for c in task.ground_truth(before.model_copy(deep=True))])
    print("has utility check:", hasattr(task, "utility"))
