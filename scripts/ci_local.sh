#!/usr/bin/env bash
# Local CI equivalent of .github/workflows/ci.yml (used when GitHub Actions is
# not wired to a remote). Runs compile, full tests, CLI/API/Core E2E and the
# cross-platform Electron desktop checks. SwiftUI legacy has been retired.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== compile =="
python3.11 -B -m compileall -q src/fish_harness tests scripts/e2e

echo "== unit/integration tests =="
python3.11 -B -m unittest discover -s tests -p 'test_*.py'

echo "== CLI E2E =="
python3.11 -B scripts/e2e/cli_e2e.py

echo "== API E2E =="
python3.11 -B scripts/e2e/api_e2e.py

echo "== Core E2E =="
python3.11 -B scripts/e2e/core_e2e.py

if [ -d "$ROOT/apps/desktop/node_modules" ]; then
  echo "== Electron desktop =="
  (cd "$ROOT/apps/desktop" && npm run typecheck && npm test && npm run build && npm run smoke)
else
  echo "Electron desktop: apps/desktop/node_modules missing (skipped)"
fi

echo "CI_LOCAL_OK"
