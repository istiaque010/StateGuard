#!/usr/bin/env bash
# Reproduce every result from one code version. Timing runs last and alone.
set -u
cd "$(dirname "$0")"
PY=".venv/Scripts/python.exe"
[ -x "$PY" ] || PY=".venv/bin/python"
export PYTHONHASHSEED=0

"$PY" -m pip freeze > results/environment.txt
"$PY" -X utf8 -m pytest tests -q > results/tests.log 2>&1; echo "tests exit=$?"
"$PY" -X utf8 experiments/e1_agentdojo.py > results/e1.log 2>&1; echo "e1 exit=$?"
"$PY" -X utf8 experiments/e2_fuzz.py > results/e2.log 2>&1; echo "e2 exit=$?"
"$PY" -X utf8 experiments/e3_scenarios.py > results/e3.log 2>&1; echo "e3 exit=$?"
"$PY" -X utf8 experiments/e4_faults.py > results/e4.log 2>&1; echo "e4 exit=$?"
"$PY" -X utf8 experiments/e5_timing.py > results/e5.log 2>&1; echo "e5 exit=$?"
# Needs TYPESAFE_API_KEY or .env: answers are cached, but the latency stage always calls the service.
"$PY" -X utf8 experiments/e6_jev.py > results/e6.log 2>&1; echo "e6 exit=$?"
# E7 needs Ollama with qwen2.5:7b and takes about 2.5 hours, so it is not run by default:
# (cd experiments && PYTHONHASHSEED=0 "../$PY" -X utf8 e7_live.py && PYTHONHASHSEED=0 "../$PY" -X utf8 e7_replicate.py)
# E8 and E9 need Ollama too. E8 takes about 1.6 hours of agent time. Don't run E9 alongside anything else, because it measures latency:
# (cd experiments && PYTHONHASHSEED=0 "../$PY" -X utf8 e8_fix.py && PYTHONHASHSEED=0 "../$PY" -X utf8 e9_semantic.py)
echo finished
