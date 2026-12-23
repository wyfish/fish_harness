#!/usr/bin/env python3
"""Workflow Watchdog — L3 enforcement layer for unauthorized git commits.

Inspects git commits made in a time window. For each commit, verifies that
.hermes/state/ contains matching workflow artifacts (lane_event, plan,
task, or review JSONs). Commits without any state artifacts are flagged
as unauthorized — a sign that work bypassed the workflow harness entirely.

Intended to run as a cron job every 30 minutes:
  */30 * * * * cd /path/to/repo && python3 workflow-watchdog.py --json >> watchdog.log

Usage:
  # Check commits in the last hour (default)
  python3 workflow-watchdog.py

  # Check commits since a specific time
  python3 workflow-watchdog.py --since "2026-08-11T12:00:00"

  # JSON output for integration
  python3 workflow-watchdog.py --json

  # Custom state directory
  python3 workflow-watchdog.py --state-dir .hermes/state

Authorized check — a commit is authorized if it has at least ONE matching artifact
in the state directory:
  - A lane_event.json covering the commit timestamp
  - A plan.json that was written within the time window
  - Any task/*.json with a ts field near the commit
  - Any reviews/*.json with a ts field near the commit
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from archive_ledger import read_input_json, safe_input_descriptor, INPUT_ERRORS, MAX_EVIDENCE_FILES

STATE_ARTIFACTS = [
    "lane_event.json",
    "plan.json",
    "verification.json",
]
STATE_GLOBS = ["tasks/*.json", "reviews/*.json"]

# Tolerance window: we accept state artifacts written within ± this many minutes
# of the commit time.
ARTIFACT_TOLERANCE_MINUTES = 120


def git_log_since(since: str, repo: Path | None = None) -> list[dict]:
    """Return list of commits since a given ISO timestamp."""
    cmd = [
        "git", "log",
        f"--since={since}",
        "--format=%H%n%aI%n%s%n---",
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, cwd=repo, timeout=30,
    )
    if result.returncode != 0:
        raise ValueError(f"git log failed ({result.returncode}): {result.stderr.strip()}")

    commits = []
    for block in result.stdout.strip().split("---"):
        block = block.strip()
        if not block:
            continue
        lines = block.split("\n")
        if len(lines) >= 3:
            commits.append({
                "hash": lines[0],
                "timestamp": lines[1],
                "subject": lines[2],
            })
    return commits


def _parse_iso(ts: str) -> datetime:
    """Parse an ISO timestamp, stripping timezone suffix."""
    ts = ts.replace("Z", "+00:00")
    # Try with timezone
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        pass
    # Fall back: strip tz and treat as UTC
    if "+" in ts:
        ts = ts[: ts.rindex("+")]
    elif ts.endswith("+00:00"):
        ts = ts[:-6]
    return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)


def _commit_candidate(repo, commit_hash, state_dir):
    """Use the shared candidate algorithm over a real exported commit tree."""
    import tempfile
    import tarfile
    import io
    from gate_enforcer import compute_candidate_fingerprint
    result = subprocess.run(["git", "archive", "--format=tar", commit_hash], cwd=repo,
                            capture_output=True, timeout=30, check=False)
    if result.returncode:
        raise ValueError(f"git archive failed ({result.returncode})")
    with tempfile.TemporaryDirectory(prefix="watchdog-", dir=str(Path.home()/".hermes/cache/scratch")) as tmp:
        root = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
            for member in archive.getmembers():
                destination = (root / member.name).resolve()
                if root not in destination.parents or member.issym() or member.islnk():
                    raise ValueError("Unsafe commit archive member")
            # Only regular files/directories are accepted; devices/FIFOs rejected.
            if any(not (m.isfile() or m.isdir()) for m in archive.getmembers()):
                raise ValueError("Unsupported commit archive member")
            archive.extractall(root)
        repository = Path(repo or Path.cwd()).resolve()
        try:
            excluded = root / state_dir.resolve().relative_to(repository)
        except ValueError:
            excluded = root / ".hermes/state"
        return compute_candidate_fingerprint(root, excluded)


def _has_state_artifacts(state_dir, commit, repo=None, artifacts=None, archive_receipts=None):
    """No timestamps or existence authorization: exact commit/candidate/lane only."""
    if not isinstance(commit, dict):
        return False  # Old timestamp-only API is deliberately fail closed.
    actual = _commit_candidate(repo, commit["hash"], state_dir)
    from gate_enforcer import _validate_archived_lane_event
    for directory, receipt in (archive_receipts or []):
        if receipt["candidate_fingerprint"] != actual:
            continue
        data = read_input_json(directory / "evidence/verification.json")
        # A pre-commit frozen-candidate receipt can bind a subsequent commit by
        # its exact exported tree; explicit commit identifiers must still match.
        if data.get("commit") and data["commit"] != commit["hash"]:
            continue
        signature_error = _validate_archived_lane_event(
            directory, receipt.get("route"), Path(repo or Path.cwd()),
            candidate_fingerprint=actual, commit=commit["hash"])
        if signature_error:
            raise ValueError("Archived authorization invalid: " + signature_error)
        return receipt["lane_id"] == data["lane_id"]
    return False


def _read_archive_receipts(state_dir):
    from archive_ledger import validate_archive_receipt
    rows, errors = [], []
    root = state_dir.parent / "archive"
    if not os.path.lexists(root):
        return rows, errors
    def scan_error(exc):
        raise exc
    with safe_input_descriptor(root, directory=True):
        pass
    count = 0
    for base, dirs, files in os.walk(root, onerror=scan_error):
        for name in dirs:
            with safe_input_descriptor(Path(base) / name, directory=True):
                pass
        if "receipt.json" not in files and "receipt.json" not in dirs:
            continue
        directory = Path(base)
        count += 1
        if count > MAX_EVIDENCE_FILES:
            raise ValueError("Archive receipt count budget exceeded")
        try:
            rows.append((directory, validate_archive_receipt(directory)))
        except INPUT_ERRORS as exc:
            errors.append(f"{directory}: {exc}")
    return rows, errors


def _read_artifacts(state_dir):
    artifacts, errors = {}, []
    if not state_dir.is_dir():
        return {}, [f"State directory missing: {state_dir}"]
    with safe_input_descriptor(state_dir, directory=True):
        pass
    paths = [state_dir / name for name in STATE_ARTIFACTS]
    def scan_error(exc):
        raise exc
    for subdir in ("tasks", "reviews"):
        directory = state_dir / subdir
        if os.path.lexists(directory):
            with safe_input_descriptor(directory, directory=True):
                pass
            for base, dirs, files in os.walk(directory, onerror=scan_error):
                for name in dirs:
                    with safe_input_descriptor(Path(base) / name, directory=True):
                        pass
                paths.extend(Path(base) / name for name in files if name.endswith(".json"))
                if len(paths) > MAX_EVIDENCE_FILES:
                    raise ValueError("State artifact count budget exceeded")
    for path in paths:
        if not os.path.lexists(path):
            continue
        try:
            data = read_input_json(path)
            if not isinstance(data, dict):
                raise ValueError("Artifact root must be object")
            artifacts[path.relative_to(state_dir).as_posix()] = data
        except INPUT_ERRORS as exc:
            errors.append(f"{path}: {exc}")
    return artifacts, errors



def run_watchdog(
    state_dir: Path,
    since: str | None = None,
    repo: Path | None = None,
) -> dict:
    """Run the watchdog scan. Returns structured result."""
    if since is None:
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

    scan_errors = []
    try:
        commits = git_log_since(since, repo)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        commits = []
        scan_errors.append(str(exc))
    try:
        artifacts, artifact_errors = _read_artifacts(state_dir)
        scan_errors.extend(artifact_errors)
    except INPUT_ERRORS as exc:
        artifacts = {}
        scan_errors.append(str(exc))
    try:
        archive_receipts, receipt_errors = _read_archive_receipts(state_dir)
        scan_errors.extend(receipt_errors)
    except INPUT_ERRORS as exc:
        archive_receipts = []
        scan_errors.append(str(exc))
    unauthorized = []
    for commit in commits:
        try:
            authorized = _has_state_artifacts(state_dir, commit, repo, artifacts, archive_receipts)
        except (*INPUT_ERRORS, tarfile.TarError, subprocess.TimeoutExpired) as exc:
            authorized = False
            scan_errors.append(f"commit {commit['hash']}: {exc}")
        if not authorized:
            unauthorized.append(commit)

    # 3. Check post-fix obligations (hotfix 24h regression test tracking).
    # Structured output only — never print inside run_watchdog(): --json mode
    # must emit pure JSON (printing here corrupted JSON parsing and the
    # wrapper's unauthorized_count grep), and a violation must affect `clean`
    # (and thus the exit code) or the alert is silently swallowed.
    overdue_obligations = []
    obligations_corrupt = False
    obligations_file = state_dir / "post_fix_obligations.json"
    if os.path.lexists(obligations_file):
        try:
            obligations = read_input_json(obligations_file, list)
            if not isinstance(obligations, list) or not all(isinstance(obligation, dict) for obligation in obligations):
                raise ValueError("post_fix_obligations.json root must be an array of objects")
            now = datetime.now(timezone.utc)
            for o in obligations:
                if not isinstance(o.get("due"), str):
                    raise ValueError("Obligation due must be a string")
                if o.get("status") == "resolved":
                    continue
                try:
                    if not isinstance(o.get("due"), str):
                        raise ValueError("Obligation due must be a string")
                    due = datetime.fromisoformat(o["due"])
                    if due.tzinfo is None:
                        due = due.replace(tzinfo=timezone.utc)
                    if now > due:
                        overdue_obligations.append(o)
                except (ValueError, KeyError):
                    overdue_obligations.append(o)
        except INPUT_ERRORS as exc:
            scan_errors.append(f"{obligations_file}: {exc}")
            obligations_corrupt = True

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scan_errors": scan_errors,
        "scan_error": bool(scan_errors),
        "since": since,
        "total_commits": len(commits),
        "unauthorized_count": len(unauthorized),
        "unauthorized": unauthorized,
        "overdue_obligations_count": len(overdue_obligations),
        "overdue_obligations": overdue_obligations,
        "post_fix_obligations_corrupt": obligations_corrupt,
        "clean": len(unauthorized) == 0 and len(overdue_obligations) == 0 and not obligations_corrupt and not scan_errors,
    }


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Workflow Watchdog — L3 enforcement: detect commits that bypassed the harness.",
    )
    parser.add_argument(
        "--state-dir", default=".hermes/state",
        help="Path to .hermes/state directory (default: .hermes/state)",
    )
    parser.add_argument(
        "--since",
        help="ISO timestamp to scan from (default: 1 hour ago). Example: 2026-08-11T12:00:00",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output results in JSON format",
    )
    parser.add_argument(
        "--repo",
        help="Path to git repository (default: current directory)",
    )
    args = parser.parse_args()

    state_dir = Path(args.state_dir)
    repo = Path(args.repo) if args.repo else None

    result = run_watchdog(
        state_dir=state_dir,
        since=args.since,
        repo=repo,
    )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\nWorkflow Watchdog — L3 Enforcement Report")
        print(f"==========================================")
        print(f"Checked:  {result['checked_at']}")
        print(f"Window:   since {result['since']}")
        print(f"Commits:  {result['total_commits']} total, "
              f"{result['unauthorized_count']} unauthorized")
        if result["unauthorized"]:
            print(f"\n⚠  UNAUTHORIZED COMMITS (bypassed harness):")
            for c in result["unauthorized"]:
                print(f"  {c['hash'][:10]}  {c['timestamp'][:19]}  {c['subject'][:80]}")
            print(f"\nThese commits have no matching artifacts in {state_dir.resolve()}/")
            print("No verified candidate-bound archive receipt matches this commit.")
        elif result["clean"]:
            print(f"\n✓ All scanned commits have candidate-bound archive evidence.")
        for error in result["scan_errors"]:
            print(f"SCAN ERROR: {error}", file=sys.stderr)

        if result["overdue_obligations"]:
            print(f"\n⚠  OVERDUE POST-FIX OBLIGATIONS ({result['overdue_obligations_count']}):")
            for o in result["overdue_obligations"][:5]:
                print(f"  {o.get('incident_id')}: {str(o.get('task', ''))[:80]} (due: {str(o.get('due', ''))[:19]})")
            print(f"\nHotfix regression tests were due within 24h of the fix. "
                  f"Resolve with: python3.11 hotfix-execution/scripts/track_post_fix_obligation.py resolve "
                  f"--incident-id <id> --state-dir {state_dir}")

    sys.exit(0 if result["clean"] else 1)


if __name__ == "__main__":
    main()
