#!/usr/bin/env bash
# Automated review checks — runs lint, type, secret, and dependency scans
# on the changed surface. Used by dual-review's Quality Review step.
#
# Usage (from project root):
#   bash dual-review/scripts/run-automated-checks.sh
#   bash dual-review/scripts/run-automated-checks.sh --json
#   bash dual-review/scripts/run-automated-checks.sh --files "src/a.py,src/b.py"
#   bash dual-review/scripts/run-automated-checks.sh --root /path/to/repo --json
#
# bash 3.2 compatible (macOS default): no associative arrays.
set -uo pipefail

ROOT="."
JSON_MODE=0
FOCUS_FILES=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --json) JSON_MODE=1; shift ;;
    --files) FOCUS_FILES="$2"; shift 2 ;;
    --root) ROOT="$2"; shift 2 ;;
    *) shift ;;
  esac
done

cd "$ROOT" 2>/dev/null || { echo '{"error":"cannot cd to project root"}' >&2; exit 1; }
FOCUS_FILES="${FOCUS_FILES//,/ }"

STATUS="PASS"
LINT_RESULT="SKIP"
TYPECHECK_RESULT="SKIP"
SECRETS_RESULT="SKIP"
DEPS_RESULT="SKIP"
SYNTAX_RESULT="SKIP"


run_check() {
  local name="$1"; shift
  if "$@" >&2; then
    case "$name" in
      lint) LINT_RESULT="PASS" ;;
      typecheck) TYPECHECK_RESULT="PASS" ;;
      secrets) SECRETS_RESULT="PASS" ;;
      deps) DEPS_RESULT="PASS" ;;
      syntax) SYNTAX_RESULT="PASS" ;;
    esac
  else
    STATUS="FAIL"

    case "$name" in
      lint) LINT_RESULT="FAIL" ;;
      typecheck) TYPECHECK_RESULT="FAIL" ;;
      secrets) SECRETS_RESULT="FAIL" ;;
      deps) DEPS_RESULT="FAIL" ;;
      syntax) SYNTAX_RESULT="FAIL" ;;
    esac
  fi
}

# ── Lint ──
if command -v ruff >/dev/null 2>&1; then
  if [ -n "$FOCUS_FILES" ]; then
    run_check "lint" ruff check $FOCUS_FILES
  else
    run_check "lint" ruff check .
  fi
else
  LINT_RESULT="NOT_RUN (ruff not found)"
fi

# ── Type check ──
if command -v mypy >/dev/null 2>&1; then
  if [ -n "$FOCUS_FILES" ]; then
    run_check "typecheck" mypy $FOCUS_FILES
  else
    run_check "typecheck" mypy .
  fi
elif command -v pyright >/dev/null 2>&1; then
  run_check "typecheck" pyright ${FOCUS_FILES:-.}
else
  TYPECHECK_RESULT="NOT_RUN (mypy/pyright not found)"
fi

# ── Secret detection ──
if command -v gitleaks >/dev/null 2>&1 && [ -z "$FOCUS_FILES" ]; then
  run_check "secrets" gitleaks detect --no-git -v
elif command -v rg >/dev/null 2>&1; then
  # Basic secret patterns via ripgrep
  PATTERNS='(password|secret|token|api_key|private_key)[[:space:]]*=[[:space:]]*["'"'"'][^"'"'"']{8,}'
  rg -q "$PATTERNS" ${FOCUS_FILES:-.}
  case "$?" in
    0) SECRETS_RESULT="WARN (potential secrets in code)" ;;
    1) SECRETS_RESULT="PASS" ;;
    *) SECRETS_RESULT="FAIL"; STATUS="FAIL" ;;
  esac
else
  SECRETS_RESULT="NOT_RUN"
fi

# ── Dependency audit ──
if [ -f "requirements.txt" ] || [ -f "pyproject.toml" ]; then
  if command -v safety >/dev/null 2>&1; then
    run_check "deps" safety check
  elif command -v pip-audit >/dev/null 2>&1; then
    run_check "deps" pip-audit
  else
    DEPS_RESULT="NOT_RUN (safety/pip-audit not found)"
  fi
else
  DEPS_RESULT="SKIP (no Python deps file)"
fi

# ── Syntax check ──
# Only Python files are compile()-checked; .sh files get bash -n, other
# extensions are skipped (compiling shell/markdown with python3 always fails).
if [ -n "$FOCUS_FILES" ]; then
  SYNTAX_OK=0
  for f in $FOCUS_FILES; do
    [ -f "$f" ] || { SYNTAX_OK=1; continue; }
    case "$f" in
      *.py)
        python3 -c 'import pathlib, sys; compile(pathlib.Path(sys.argv[1]).read_text(), sys.argv[1], "exec")' "$f" >&2 || SYNTAX_OK=1
        ;;
      *.sh)
        bash -n "$f" >&2 || SYNTAX_OK=1
        ;;
      *) ;; # non-code file: nothing to syntax-check
    esac
  done

  if [ "$SYNTAX_OK" -eq 0 ]; then
    SYNTAX_RESULT="PASS"
  else
    SYNTAX_RESULT="FAIL"

    STATUS="FAIL"
  fi
else
  SYNTAX_RESULT="SKIP (no focus files)"
fi

# ── Output ──
if [ "$JSON_MODE" -eq 1 ]; then
  printf '{\n  "status": "%s",\n  "results": {\n    "lint": "%s",\n    "typecheck": "%s",\n    "secrets": "%s",\n    "deps": "%s",\n    "syntax": "%s"\n  }\n}\n' \
    "$STATUS" "$LINT_RESULT" "$TYPECHECK_RESULT" "$SECRETS_RESULT" "$DEPS_RESULT" "$SYNTAX_RESULT"
else
  echo ""
  echo "Automated Review Checks"
  echo "========================"
  printf "  %-15s %s\n" "lint:" "$LINT_RESULT"
  printf "  %-15s %s\n" "typecheck:" "$TYPECHECK_RESULT"
  printf "  %-15s %s\n" "secrets:" "$SECRETS_RESULT"
  printf "  %-15s %s\n" "deps:" "$DEPS_RESULT"
  printf "  %-15s %s\n" "syntax:" "$SYNTAX_RESULT"
  echo "------------------------"
  echo "  STATUS: $STATUS"
fi

[ "$STATUS" = "PASS" ] && exit 0 || exit 1
