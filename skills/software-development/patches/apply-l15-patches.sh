#!/bin/bash
# L1.5 Guard Patches — apply to Hermes model_tools.py after updates
# Generated: 2026-08-14
# Usage: bash patches/apply-l15-patches.sh [hermes-agent-dir]
#
# Applies the following enhancements to model_tools.py:
#   1. Terminal write detection: 30+ modes (touch, mkdir, ln, curl, wget,
#      tar, zip, git clone, pip, npm, heredoc, inline Python, perl/ruby/node,
#      gcc/clang/go build, openssl, scp, sqlite3, chmod/chown, base64 obfuscation,
#      generic absolute-path fallback)
#   2. cd-aware relative-path resolution (R1) — closes cd-relative redirect
#   3. hermes-home allowlist exemption (R2) — no longer exempts the whole home tree
#   4. fail-closed token validation (R3/R4/R5): corrupt/future/stale/unknown-route
#      tokens block instead of failing open
#   5. HMAC-signed lane_event token (R6): guard verifies signature
#   6. execute_code nested terminal()/shutil/os/subprocess write detection (P1-2)
#   7. Guard bypass permanently disabled (HERMES_WORKFLOW_GUARD removed)
#   8. Uninitialized project detection (git repos without .hermes/state/ blocked)
#   9. Intercepted tools expanded: 4→11 (write_file, patch, terminal,
#      execute_code, delegate_task, skill_manage, cronjob, browser_click,
#      browser_type, browser_press, process)
#  10. Read-only terminal allowlist (R7): non-readonly commands treated as
#      potential writes when no valid token exists
#  11. home/.hermes no longer treated as a project root (fixes false positive)
#
# R9 (filesystem-permission gate: tool-guard.py lock/unlock) lives in the pack's
# scripts/tool-guard.py, not in this patch.

set -euo pipefail

HERMES_DIR="${1:-$HOME/.hermes/hermes-agent}"
PATCH_FILE="$(cd "$(dirname "$0")" && pwd -P)/hermes-l15-guard.patch"

if [ ! -f "$PATCH_FILE" ]; then
    echo "ERROR: Patch file not found: $PATCH_FILE"
    exit 1
fi

cd "$HERMES_DIR"
echo "Applying L1.5 guard patches to $HERMES_DIR ..."

# Marker-only skipping is unsafe: schema1 and schema2 share the same marker.
# The checked installer accepts only known full-file preimages, validates the
# incremental upgrade candidate's schema2 AST, and refuses unknown custom edits.
PATCH_DIR="$(dirname "$PATCH_FILE")"
PY="${L15_PYTHON:-python3.11}"
command -v "$PY" >/dev/null 2>&1 || { echo "ERROR: Python 3.11 required (or set L15_PYTHON)" >&2; exit 1; }
exec "$PY" "$PATCH_DIR/apply-l15-checked.py" "$HERMES_DIR"
