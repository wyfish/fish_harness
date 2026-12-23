#!/usr/bin/env bash
# dispatch-check.sh — Pre-dispatch safety wrapper for the pack control-plane.
#
# Chains the tier-1 orchestration scripts into one call:
#   1. plan_guardrail.py check        — plan validity (cycles/AC/injection; overlap
#                                      left to pre_dispatch_validator to avoid dupes)
#   2. pre_dispatch_validator.py      — file/DB/API conflict + git-diff drift
#   3. daily_log.py record (optional) — record a task outcome
#
# Usage:
#   bash dispatch-check.sh <plan.json>                 # run guardrail + predispatch
#   bash dispatch-check.sh <plan.json> --phase 2       # pass phase to predispatch
#   bash dispatch-check.sh <plan.json> --log "T4 PASS" # also record a daily log
#   bash dispatch-check.sh <plan.json> --quiet         # only exit code + verdict
#
# Exit codes:
#   0  all checks PASS
#   1  any check FAILED (BLOCKER / non-zero validator)
#   2  usage/argument error
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACK_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

# Python >= 3.10 selection (aligns with pack-support.yaml)
PY310=""
for cand in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY310="$cand"
    break
  fi
done
if [ -z "$PY310" ]; then
  echo "dispatch-check: FATAL: Python >= 3.10 required (see pack-support.yaml)" >&2
  exit 2
fi

PLAN=""
PHASE="1"
LOG_ENTRY=""
QUIET=0

usage() {
  echo "Usage: $0 <plan.json> [--phase N] [--log \"TASK VERDICT PITFALL\"] [--quiet]"
  exit 2
}

[ $# -ge 1 ] || usage
PLAN="$1"
shift
while [ $# -gt 0 ]; do
  case "$1" in
    --phase) PHASE="$2"; shift 2 ;;
    --log) LOG_ENTRY="$2"; shift 2 ;;
    --quiet) QUIET=1; shift ;;
    *) usage ;;
  esac
done

if [ ! -f "$PLAN" ]; then
  echo "dispatch-check: ERROR: plan.json not found: $PLAN" >&2
  exit 2
fi

status=0

run_check() {
  local name="$1"; shift
  local out rc
  out="$("$@" 2>&1)"; rc=$?
  if [ $rc -eq 0 ]; then
    [ $QUIET -eq 0 ] && echo "[PASS] $name"
  else
    echo "[FAIL] $name (exit $rc)"
    echo "$out" | sed 's/^/    /'
    status=1
  fi
}

[ $QUIET -eq 0 ] && echo "=== dispatch-check: $PLAN (phase $PHASE) ==="

run_check "plan_guardrail" "$PY310" "$SCRIPT_DIR/plan_guardrail.py" check --plan-file "$PLAN" --categories cycles,orphans,ac_completeness,handoff_hooks,injection,injection_semantic
run_check "pre_dispatch_validator" "$PY310" "$SCRIPT_DIR/pre_dispatch_validator.py" "$PLAN" --phase "$PHASE"

if [ -n "$LOG_ENTRY" ]; then
  # daily_log record: "TASK_ID VERDICT [pitfall1,pitfall2...]" — split task/verdict,
  # pitfalls as JSON array
  read -r TASK_ID VERDICT PITFALLS_RAW <<< "$LOG_ENTRY"
  if [ -n "$TASK_ID" ] && [ -n "$VERDICT" ]; then
    PITFALLS_JSON="[]"
    if [ -n "$PITFALLS_RAW" ]; then
      # accept comma-separated list, emit JSON array
      PITFALLS_JSON="[\"$(echo "$PITFALLS_RAW" | sed 's/,/","/g')\"]"
    fi
    run_check "daily_log record" "$PY310" "$SCRIPT_DIR/daily_log.py" record \
      --task-id "$TASK_ID" --verdict "$VERDICT" --pitfalls "$PITFALLS_JSON"
  else
    echo "dispatch-check: WARN: --log expects \"TASK_ID VERDICT [pitfall1,pitfall2...]\" (got: $LOG_ENTRY)" >&2
  fi
fi

if [ $status -eq 0 ]; then
  [ $QUIET -eq 0 ] && echo "=== dispatch-check: ALL PASS ==="
  exit 0
else
  echo "=== dispatch-check: FAILURES PRESENT (fix plan before spawning subagents) ==="
  exit 1
fi
