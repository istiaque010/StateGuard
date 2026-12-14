#!/usr/bin/env bash
# Clef E12 rerun on an idle machine (2026-12-03), matching the JEV idle rerun of 2026-11-23.
# Semantic time comes from recorded cache latencies, so no new paid calls are expected.
# The existing results/clef/e12_runtime*.json are backed up first and restored afterwards;
# the new run is saved as results/clef/e12_runtime_idle.json and e12_runtime_steps_idle.json.
set -u
cd "$(dirname "$0")/.."
PY="$(pwd)/.venv/Scripts/python.exe"
export PYTHONHASHSEED=0 STATEGUARD_CLASSIFIER=clef
R=results/clef; B=$R/pre_idle_backup_2026-12-03
mkdir -p "$B"; [ -f "$B/CHECKSUMS.sha256" ] && { echo "backup exists; keeping it"; } || {
  cp -p $R/e12_runtime.json $R/e12_runtime_steps.json $R/e12.log "$B/"
sha256sum $B/* > $B/CHECKSUMS.sha256; }

LOG=$R/timing_cpu_idle.log; : > "$LOG"
( while true; do
    c=$(powershell -NoProfile -Command "(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average" </dev/null)
    c=$(echo "$c" | tr -dc '0-9')
    echo "$(date +%T) cpu=$c" >> "$LOG"; sleep 15
  done ) &
MON=$!

echo "start $(date)" > $R/e12_idle.log
(cd experiments && "$PY" -X utf8 e12_runtime.py) >> $R/e12_idle.log 2>&1
code=$?
echo "e12 exit=$code $(date)" >> $R/e12_idle.log
kill $MON 2>/dev/null

if [ $code -eq 0 ]; then
  mv $R/e12_runtime.json $R/e12_runtime_idle.json
  mv $R/e12_runtime_steps.json $R/e12_runtime_steps_idle.json
fi
cp -p "$B/e12_runtime.json" "$B/e12_runtime_steps.json" "$B/e12.log" $R/
ok=1; for f in e12_runtime.json e12_runtime_steps.json e12.log; do cmp -s "$B/$f" "$R/$f" || ok=0; done
[ $ok -eq 1 ] && echo "originals restored intact" >> $R/e12_idle.log || echo "ORIGINAL RESTORE MISMATCH" >> $R/e12_idle.log
echo done >> $R/e12_idle.log
