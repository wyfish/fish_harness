#!/usr/bin/env bash
# Pack-only audit-completion hook. Install by copying this exact source into
# the pack's .git/hooks/pre-commit; do not install into external projects.
set -uo pipefail
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || exit 1
if [ -z "$ROOT" ] || [ ! -x "$ROOT/scripts/run-pack-audit.sh" ] || [ ! -f "$ROOT/scripts/tool-guard.py" ]; then
  echo "pre-commit: required pack audit/guard missing; commit blocked" >&2
  exit 1
fi
PY=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then
    PY="$candidate"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "pre-commit: Python >=3.10 unavailable; commit blocked" >&2
  exit 1
fi
cd "$ROOT" || exit 1
# Preserve Git's actual index, including a partial-commit temporary index.
# No tests run here, so there are no nested fixture repositories to sanitize.
if ! "$PY" "$ROOT/scripts/tool-guard.py" block; then
  echo "pre-commit: TOOL GUARD failed; commit blocked" >&2
  exit 1
fi
echo "pre-commit: checking completed pack audit ..."
if bash "$ROOT/scripts/run-pack-audit.sh" --check; then
  echo "pre-commit: current audit PASS reused; no tests rerun"
  exit 0
fi
echo "pre-commit: audit missing/stale or index differs; run scripts/run-pack-audit.sh once, then stage that candidate" >&2
exit 1
