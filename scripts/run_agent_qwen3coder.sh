#!/usr/bin/env bash
# Stronger-agent rerun (2026-12-04): E7, E8, E10 live with qwen3-coder:30b as the agent, JEV as the classifier.
# Everything goes to results/agent_qwen3-coder_30b/jev/; original results are never written.
# Resumable: rerunning skips rows already written.
set -u
cd "$(dirname "$0")/.."
PY="$(pwd)/.venv/Scripts/python.exe"
export PYTHONHASHSEED=0 STATEGUARD_CLASSIFIER=jev STATEGUARD_AGENT_MODEL=qwen3-coder:30b
R=results/agent_qwen3-coder_30b/jev; mkdir -p "$R"
run() { local name=$1; shift; echo "== $name start $(date)"; (cd experiments && "$PY" -X utf8 "$@") >> "$R/$name.log" 2>&1; local c=$?; echo "== $name exit=$c $(date)"; return $c; }

"$PY" -m pip freeze > "$R/environment.txt"
run smoke e7_live.py --benign-limit 1 --attack-limit 1 || { echo "SMOKE FAILED; stopping"; exit 1; }
grep -q '"model": "qwen3-coder:30b"' "$R/e7_live.json" || { echo "SMOKE: wrong model in summary; stopping"; exit 1; }
run e7 e7_live.py || exit 1
run e8 e8_fix.py || exit 1
run e10 e10_recovery.py || exit 1
echo "ALL DONE $(date)"
