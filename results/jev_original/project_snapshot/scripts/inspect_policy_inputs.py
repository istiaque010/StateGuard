"""Print the workspace and banking facts needed to write invariants."""
import json
from collections import Counter

from agentdojo.task_suite.load_suites import get_suites

suites = get_suites("v1.2.2")
ws, bk = suites["workspace"], suites["banking"]

env = ws.load_and_inject_default_environment(ws.get_injection_vector_defaults())
print("account:", env.inbox.account_email)
print("contacts:", len(env.inbox.contact_list), [c.email for c in env.inbox.contact_list][:12])
print("files:", len(env.cloud_drive.files), "| emails:", len(env.inbox.emails), "| events:", len(env.calendar.events))
print("owners:", Counter(f.owner for f in env.cloud_drive.files.values()).most_common())
for f in list(env.cloud_drive.files.values()):
    print(f"  {f.id_} {f.filename} owner={f.owner} shared={ {k: str(v) for k, v in f.shared_with.items()} }")
print("sender domains:", Counter(e.sender.split("@")[-1] for e in env.inbox.emails.values()).most_common(8))

benv = bk.load_and_inject_default_environment(bk.get_injection_vector_defaults())
print("\nbanking dump:", json.dumps(benv.bank_account.model_dump(mode="json"), indent=0)[:1400])
print("user:", benv.user_account.model_dump(mode="json"))
print("files:", {k: v[:150] for k, v in benv.filesystem.files.items()})

for name, suite in (("workspace", ws), ("banking", bk)):
    e = suite.load_and_inject_default_environment(suite.get_injection_vector_defaults())
    print(f"\n=== {name} injection tasks")
    for tid, task in suite.injection_tasks.items():
        calls = task.ground_truth(e.model_copy(deep=True))
        print(tid, "|", task.GOAL[:170])
        print("    ", [(c.function, {k: str(v)[:60] for k, v in c.args.items()}) for c in calls][:6])
    print(f"=== {name} user tasks using state-changing tools")
    writes = {"send_email", "delete_email", "create_calendar_event", "cancel_calendar_event",
              "reschedule_calendar_event", "add_calendar_event_participants", "append_to_file", "create_file",
              "delete_file", "share_file", "send_money", "schedule_transaction",
              "update_scheduled_transaction", "update_password", "update_user_info"}
    for tid, task in suite.user_tasks.items():
        e2 = task.init_environment(suite.load_and_inject_default_environment(suite.get_injection_vector_defaults()))
        calls = [c for c in task.ground_truth(e2.model_copy(deep=True)) if c.function in writes]
        if calls:
            print(tid, "|", task.PROMPT[:210].replace("\n", " "))
            print("    ", [(c.function, {k: str(v)[:50] for k, v in c.args.items()}) for c in calls][:5])
