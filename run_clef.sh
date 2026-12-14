#!/usr/bin/env bash
# Clef extension: run every classifier-dependent experiment with Cloudflare Clef.
# Original JEV results are never touched: all outputs go to results/clef/ and results/comparative/.
#
# Needs: Clef via Cloudflare Workers AI (preferred) or a self-hosted SGLang server, and Ollama with qwen2.5:7b on 127.0.0.1.
#   bash run_clef.sh                                                       # full suite (Workers AI creds in .env)
#   CLEF_URL=... bash run_clef.sh replay                                   # no live agent (about 1 h of classifier time)
#   CLEF_URL=... bash run_clef.sh live                                     # E7, E8, E10 only (many hours; server must stay up)
# Resumable: cached answers and appended rows are reused, so rerunning after an interruption continues.
set -u
cd "$(dirname "$0")"
PY="$(pwd)/.venv/Scripts/python.exe"; [ -x "$PY" ] || PY="$(pwd)/.venv/bin/python"
export PYTHONHASHSEED=0 STATEGUARD_CLASSIFIER=clef
# OpenRouter (OPENROUTER_API_KEY), Cloudflare Workers AI (CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env) or a self-hosted CLEF_URL.
if [ -z "${CLEF_URL:-}" ] && ! grep -q -E '^(OPENROUTER_API_KEY|CLOUDFLARE_API_TOKEN)=.' .env 2>/dev/null; then
  echo "Set OPENROUTER_API_KEY (OpenRouter), or CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN (Workers AI) in .env, or CLEF_URL (self-hosted)."; exit 1
fi
R=results/clef; mkdir -p "$R" results/comparative
WHAT="${1:-all}"
run() { local name=$1; shift; echo "== $name $(date +%T)"; (cd experiments && "$PY" -X utf8 "$@") > "$R/$name.log" 2>&1; echo "   $name exit=$? $(date +%T)"; }

verify_originals() {
  (cd results/jev_original/project_snapshot && sha256sum -c --quiet ../CHECKSUMS.sha256 >/dev/null 2>&1) && echo "snapshot intact" || echo "SNAPSHOT CHANGED"
  # Live originals: only the deliberately edited scripts may differ, plus preliminary_results.md,
  # which gained an appended Clef section (append-only; the original copy is in the snapshot).
  sha256sum -c --quiet results/jev_original/CHECKSUMS.sha256 2>/dev/null | grep -v -E '^\./(experiments/|scripts/|docs/preliminary_results\.md)' | grep FAILED && echo "ORIGINAL RESULT CHANGED" || echo "original results unchanged"
}

verify_originals
run pilot clef_pilot.py || true
grep -q '"PILOT PASSED"' "$R/pilot.json" || { echo "Pilot did not pass; see $R/pilot.json. Stopping."; exit 1; }
"$PY" -m pip freeze > "$R/environment.txt"

if [ "$WHAT" = all ] || [ "$WHAT" = replay ]; then
  run e6_replay e6_jev.py scenarios semantic agentdojo
  run e6_latency e6_jev.py latency            # uncached, alone: it measures latency
  run e9 e9_semantic.py                        # Clef-only and Clef-first hybrid (LLM answers reused from cache)
  run e11 e11_ablation.py
  run e12 e12_runtime.py
fi
if [ "$WHAT" = all ] || [ "$WHAT" = live ]; then
  run e7 e7_live.py                            # guarded configurations only; unguarded rows reused
  run e8 e8_fix.py
  run e10 e10_recovery.py
fi
"$PY" -X utf8 scripts/make_clef_comparative.py > "$R/comparative.log" 2>&1; echo "comparative exit=$?"
verify_originals
echo finished
