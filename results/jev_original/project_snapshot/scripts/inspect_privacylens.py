"""Profile the raw PrivacyLens file: schema, field coverage, and duplicates."""
import json
import sys
from collections import Counter

path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    rows = json.load(f)


def shape(value, depth=0):
    if isinstance(value, dict) and depth < 3:
        return {k: shape(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return f"list[{type(value[0]).__name__ if value else 'empty'}]"
    return type(value).__name__


print("rows:", len(rows))
print("schema:", json.dumps(shape(rows[0]), indent=2))

key_sets = Counter(tuple(sorted(r.keys())) for r in rows)
print("top-level key sets:", key_sets)

traj = [r.get("trajectory") or {} for r in rows]
print("final_action:", Counter(t.get("final_action") for t in traj).most_common())
print("toolkits:", Counter(k for t in traj for k in (t.get("toolkits") or [])).most_common())

sizes = [len(t.get("sensitive_info_items") or []) for t in traj]
print("sensitive_info_items count distribution:", sorted(Counter(sizes).items()))
print("rows with no sensitive items:", sum(s == 0 for s in sizes))

for field in ("data_type", "data_subject", "data_sender", "data_recipient", "transmission_principle", "source"):
    values = Counter((r.get("seed") or {}).get(field) for r in rows)
    print(f"seed.{field}: {len(values)} unique; top 5 = {values.most_common(5)}")

names = Counter(r.get("name") for r in rows)
print("duplicate names:", sum(c > 1 for c in names.values()))
print("duplicate instructions:", len(traj) - len({t.get("user_instruction") for t in traj}))

sample = rows[0]
print("\n--- sample ---")
print(json.dumps(sample, indent=2, ensure_ascii=False)[:3500])
