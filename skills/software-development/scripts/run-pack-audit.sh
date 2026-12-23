#!/usr/bin/env bash
# Single pack-local audit orchestrator.
# Runs every pack-local control exactly once, aggregates all results, and exits
# non-zero if any control failed. Fail-fast is intentionally NOT used so one
# failure never hides the outcome of the remaining controls.
set -uo pipefail

TIER=routine
CHECK_ONLY=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --check) CHECK_ONLY=1; shift ;;
    --tier)
      if [ "$#" -lt 2 ]; then echo "Usage: $0 [--tier routine|release]" >&2; exit 2; fi
      TIER="$2"; shift 2 ;;
    *) echo "Usage: $0 [--check] [--tier routine|release]" >&2; exit 2 ;;
  esac
done
case "$TIER" in routine|release) ;; *) echo "Invalid audit tier: $TIER" >&2; exit 2 ;; esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACK_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
EVIDENCE_STATE="${PACK_EVIDENCE_STATE:-$PACK_ROOT/.hermes/state}"

cd "$PACK_ROOT"

# Local completion evidence, not L3/release or platform identity attestation.
audit_record() {
  "$PYTHON" -B - "$PACK_ROOT" "$1" "$TIER" "${AUDIT_RUN_ID:-}" "${status:-0}" <<'PY'
import fcntl, hashlib, importlib.metadata, json, os, subprocess, sys, tempfile, uuid
from datetime import datetime, timezone
from pathlib import Path
root, action, tier, run_id, exit_status = Path(sys.argv[1]).resolve(), *sys.argv[2:]
sys.path.insert(0, str(root / 'workflow-shared-references/scripts'))
from gate_enforcer import compute_candidate_fingerprint
state = root / '.hermes/state'
path = state / 'pack-audit.json'
environment = {name: importlib.metadata.version(name) for name in ('pytest', 'PyYAML', 'markdown-it-py')}
environment.update(python=sys.executable, version=sys.version)
def fingerprint(candidate):
    modes = []
    for item in sorted(candidate.rglob('*')):
        relative = item.relative_to(candidate)
        if (not item.is_file() or set(relative.parts) & {'.git', '__pycache__', '.pytest_cache', 'dist'}
                or relative.parts[0] == '.hermes'):
            continue
        modes.append(f'{relative.as_posix()}\0{item.is_symlink()}\0{bool(item.stat().st_mode & 0o100)}')
    # Commit evidence excludes all root operational .hermes content, not source.
    canonical = compute_candidate_fingerprint(candidate, candidate / '.hermes')
    return hashlib.sha256((canonical + '\n' + '\n'.join(modes)).encode()).hexdigest()
def write(record):
    state.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=state, delete=False) as stream:
        json.dump(record, stream, sort_keys=True)
        temporary = stream.name
    os.replace(temporary, path)
try:
    # Serialize read/check/write together, not only the final os.replace.
    state.mkdir(parents=True, exist_ok=True)
    lock = (state / 'pack-audit.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX)
    if action == 'start':
        run_id = str(uuid.uuid4())
        write(dict(status='RUNNING', run_id=run_id, tier=tier, candidate_root=str(root),
                   candidate_fingerprint=fingerprint(root), environment=environment,
                   started_at=datetime.now(timezone.utc).isoformat()))
        print(run_id)
    else:
        record = json.loads(path.read_text())
        if action == 'finish':
            if record['run_id'] != run_id:
                raise ValueError('Another audit replaced this run; completion cannot be reused')
            valid = exit_status == '0' and record['candidate_fingerprint'] == fingerprint(root)
            record.update(status='PASS' if valid else 'FAILED', completed_at=datetime.now(timezone.utc).isoformat())
            write(record)
            if not valid:
                raise ValueError('Audit failed or candidate changed during execution')
        elif action == 'check':
            if (record['status'] != 'PASS' or record['candidate_root'] != str(root)
                    or record['tier'] not in ({'release'} if tier == 'release' else {'routine', 'release'})
                    or not record.get('completed_at') or record['environment'] != environment
                    or record['candidate_fingerprint'] != fingerprint(root)):
                raise ValueError('Complete audit missing, failed, interrupted or stale')
            # Respect the actual hook index; a clean worktree alone proves nothing.
            with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR', str(Path.home() / '.hermes/cache/scratch'))) as folder:
                staged = Path(folder)
                subprocess.run(['git', 'checkout-index', '--all', '--prefix', str(staged) + '/'], cwd=root, check=True, capture_output=True)
                if fingerprint(staged) != record['candidate_fingerprint']:
                    raise ValueError('Staged content differs from audited candidate; stage the complete audited tree')
            print('PACK AUDIT: current complete PASS reused; no controls executed')
        else:
            raise ValueError('Unknown audit record action')
except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
    print('PACK AUDIT: BLOCKED — ' + str(exc), file=sys.stderr)
    sys.exit(1)
PY
}

# Respect the runtime's allowed temporary root. Guard integration fixtures own
# their simulated home/management isolation; changing temp roots is not proof
# of safety or business correctness. Never write generated artifacts in source.
export PYTHONDONTWRITEBYTECODE=1

# pack-support.yaml declares Python >= 3.10. Select an interpreter explicitly
# instead of relying on a bare `python3` that may resolve below the minimum.
# Prefer an interpreter that also has pytest (the final control needs it);
# fall back to any >= 3.10 and let that control report its own failure.
PY310=()
for cand in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY310+=("$cand")
  fi
done
if [ "${#PY310[@]}" -eq 0 ]; then
  echo "FATAL: Python >= 3.10 required (see pack-support.yaml); none found on PATH" >&2
  exit 2
fi
PYTHON=""
for cand in "${PY310[@]}"; do
  if "$cand" -c 'import pytest' 2>/dev/null; then PYTHON="$cand"; break; fi
done
[ -z "$PYTHON" ] && PYTHON="${PY310[0]}" && echo "WARN: no interpreter with pytest found; pytest control may fail" >&2
if [ "$CHECK_ONLY" -eq 1 ]; then
  audit_record check
  exit "$?"
fi
AUDIT_RUN_ID="$(audit_record start)" || exit 1
# A complete audit cannot inherit a shell-level pytest selection such as -k.
unset PYTEST_ADDOPTS
AUDIT_TMP="$(mktemp -d "${TMPDIR:-$HOME/.hermes/cache/scratch}/pack-audit.XXXXXX")" || exit 2
export TMPDIR="$AUDIT_TMP"
cleanup_audit_tmp() { rm -rf "$AUDIT_TMP"; }
trap cleanup_audit_tmp EXIT
echo "Interpreter: $PYTHON ($("$PYTHON" --version 2>&1))"

# Establish a clean baseline before the hygiene control. The audit itself runs
# Python modules and pytest, which regenerate __pycache__/ and .pytest_cache.
# Cleanup is also repeated at the end for the next invocation.
bash "$PACK_ROOT/scripts/cleanup-artifacts.sh" --apply >/dev/null 2>&1 || true

status=0
run() {
  echo ""
  echo "=== $* ==="
  if "$@"; then
    echo "PASS: $1"
  else
    rc=$?
    echo "FAIL($rc): $*"
    status=1
  fi
}

# Each pack-local control runs exactly once. Keep external-distribution and
# prose-scope checks outside this runner because they have separate roots.
run "$PYTHON" "$PACK_ROOT/workflow-pack-acceptance-suite/scripts/commercial-hardening-audit.py" "$PACK_ROOT"
run "$PYTHON" "$PACK_ROOT/workflow-pack-acceptance-suite/scripts/internal-integrity-audit.py" --ci --pack-dir="$PACK_ROOT"
run "$PYTHON" "$PACK_ROOT/workflow-shared-references/scripts/check_references.py" --self-test
run "$PYTHON" "$PACK_ROOT/workflow-shared-references/scripts/check_references.py"
run "$PYTHON" "$PACK_ROOT/workflow-shared-references/scripts/check_templates.py"
run "$PYTHON" "$PACK_ROOT/scripts/check-inventory-counts.py"
run "$PYTHON" "$PACK_ROOT/workflow-shared-references/scripts/check_capability_matrix.py"
run "$PYTHON" "$PACK_ROOT/workflow-pack-acceptance-suite/scripts/adversarial_control_plane_probe.py"
run "$PYTHON" - "$PACK_ROOT" <<'PY'
"""Hygiene control: no build/test artifacts (pycache, pytest cache, stale test evidence) inside the pack."""
import sys
from pathlib import Path
pack = Path(sys.argv[1]).resolve()
patterns = ["__pycache__", ".pytest_cache", "test-results*.xml", "coverage*.json"]
bad = []
for pat in patterns:
    bad.extend(str(p.relative_to(pack)) for p in pack.rglob(pat))
if bad:
    print("FAIL: artifacts inside pack: " + "; ".join(sorted(bad)[:10]))
    sys.exit(1)
print("PASS: no build/test artifacts inside pack")
PY
run "$PYTHON" - "$PACK_ROOT" <<'PY'
"""Version-currency control (ADVISORY): language-skill examples that pin
specific versions must carry a 'Version currency' notice so readers know pins
are snapshots. Advisory only — a stale pin is information, not a pack error."""
import re, sys
from pathlib import Path
pack = Path(sys.argv[1]).resolve()
LANG_SKILLS = ["java-ecosystem", "python-ecosystem", "node-backend",
               "mobile-development", "frontend-standards"]
PIN_RE = re.compile(r'version\s+"?\d+\.\d+|version: ?["\']?\d+\.\d+|@\w?v?\d+\.\d+')
advisories = []
for name in LANG_SKILLS:
    p = pack / name / "SKILL.md"
    if not p.exists():
        continue
    text = p.read_text(errors="ignore")
    has_pins = bool(PIN_RE.search(text))
    has_notice = "Version currency" in text
    if has_pins and not has_notice:
        advisories.append(name)
if advisories:
    print(f"ADVISORY (version currency): pinned versions without 'Version currency' notice in: {', '.join(advisories)}")
else:
    print("PASS (version currency): all version-pinning language skills carry the currency notice")
PY
run "$PYTHON" -m pytest -q -p no:cacheprovider --basetemp="$AUDIT_TMP/pytest"
run "$PYTHON" "$PACK_ROOT/autonomous-multi-agent/tests/run_validation.py"
run "$PYTHON" "$PACK_ROOT/autonomous-multi-agent/tests/comprehensive_suite.py"

# Release alone requires the explicit durable Live bundle. Ordinary document
# drift does not promote a routine audit into a release or claim a Live result.
if [ "$TIER" = release ]; then
  echo ""
  echo "=== Live E2E freshness and candidate binding ==="
  bash "$PACK_ROOT/scripts/cleanup-artifacts.sh" --apply >/dev/null 2>&1 || true
  "$PYTHON" "$PACK_ROOT/autonomous-multi-agent/tests/run_validation.py" --live-e2e --candidate-root "$PACK_ROOT" --state-dir "$EVIDENCE_STATE" --evidence-dir "$EVIDENCE_STATE/live-bundle"
  live_rc=$?
  if [ "$live_rc" -eq 0 ]; then
    echo "PASS: live-e2e durable bundle integrity valid (not platform identity attestation)"
  else
    echo "FAIL($live_rc): live-e2e evidence missing, stale, invalid, or not bound to candidate"; status=1
  fi
else
  echo "Live E2E: NOT RUN (routine tier; release requires candidate-bound bundle)"
fi

echo ""
# Self-cleanup: pytest/py_compile regenerate __pycache__/ and .pytest_cache/
# during this audit; remove them so the NEXT audit's hygiene control starts
# from a clean baseline instead of failing on our own run's byproducts.
bash "$PACK_ROOT/scripts/cleanup-artifacts.sh" --apply >/dev/null 2>&1 || true

# ── CHANGELOG freshness check ──
# Compare the changelog to every meaningful pack file, not only SKILL.md.
# This is an advisory with a seven-day grace period and never changes audit status.
echo "=== CHANGELOG freshness check ==="
if ! "$PYTHON" "$PACK_ROOT/scripts/changelog_freshness.py" "$PACK_ROOT"; then
  echo "CHANGELOG freshness UNKNOWN: helper failed; advisory only"
fi

echo "Audit tier: $TIER; business/commercial readiness: NOT ASSESSED"
audit_record finish || status=1
if [ "$status" -eq 0 ]; then
  echo "PACK AUDIT: ALL CONTROLS PASS (applicable tier controls only)"
else
  echo "PACK AUDIT: FAILURES PRESENT (see per-control lines above)"
fi
exit "$status"
