#!/usr/bin/env bash
# Resume E10 for the qwen3-coder:30b agent once the user's TTI timing job (c1.timing) has finished,
# so this run never disturbs their timing measurements. Rows already written are skipped.
# Safe to start repeatedly (e.g. at every logon): it exits if E10 is finished, running, or already waiting.
set -u
cd "$(dirname "$0")/.."
PY="$(pwd)/.venv/Scripts/python.exe"
export PYTHONHASHSEED=0 STATEGUARD_CLASSIFIER=jev STATEGUARD_AGENT_MODEL=qwen3-coder:30b
R=results/agent_qwen3-coder_30b/jev
HB=$R/.resumer_heartbeat
grep -q "ALL DONE" $R/run.log 2>/dev/null && exit 0
running=$(powershell -NoProfile -Command "@(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ? { \$_.CommandLine -like '*e10_recovery.py*' }).Count" </dev/null | tr -dc '0-9')
[ "${running:-0}" != "0" ] && { echo "== E10 already running; not starting a second $(date)" >> $R/run.log; exit 0; }
if [ -f $HB ] && [ $(( $(date +%s) - $(date -r $HB +%s) )) -lt 240 ]; then
  echo "== another resumer is waiting; not starting a second $(date)" >> $R/run.log; exit 0
fi
touch $HB
busy() { powershell -NoProfile -Command "@(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ? { \$_.CommandLine -like '*c1.timing*' }).Count" </dev/null | tr -dc '0-9'; }
echo "== waiting for c1.timing to finish $(date)" >> $R/run.log
while [ "$(busy)" != "0" ]; do touch $HB; sleep 120; done
echo "== e10 resume $(date)" >> $R/run.log
(cd experiments && "$PY" -X utf8 e10_recovery.py) >> $R/e10.log 2>&1
c=$?
rm -f $HB
echo "== e10 exit=$c $(date)" >> $R/run.log
[ $c -eq 0 ] && echo "ALL DONE $(date)" >> $R/run.log
exit $c
