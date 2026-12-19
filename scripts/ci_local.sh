#!/usr/bin/env bash
# Local CI equivalent of .github/workflows/ci.yml (used when GitHub Actions is
# not wired to a remote). Runs compile, full tests, E2E, desktop core tests,
# and desktop build. Reports XCTest availability honestly.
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

echo "== desktop core tests =="
if printf 'import XCTest\n' | swiftc -typecheck - >/dev/null 2>&1; then
  echo "XCTest available: yes (running swift test)"
else
  echo "XCTest available: no (Command Line Tools only; using pure-Swift self-test fallback)"
fi
bash scripts/test_desktop.sh

echo "== desktop build =="
bash scripts/build_desktop_app.sh

if [ -d "$ROOT/apps/desktop/node_modules" ]; then
  echo "== Electron desktop =="
  (cd "$ROOT/apps/desktop" && npm run typecheck && npm test && npm run build && npm run smoke)
else
  echo "Electron desktop: apps/desktop/node_modules missing (skipped)"
fi

echo "CI_LOCAL_OK"
