#!/usr/bin/env python3
"""
Archive Ledger — records and retrieves completed change context.

After final-verification COMPLETE, this script archives the change's
full context (specs, plans, reviews, evidence) into a timestamped
archive directory. Provides full audit trail of every completed change.

Usage:
    python3 archive_ledger.py record --change-id add-dark-mode --route lean \\
        --evidence .hermes/state/ --archive .hermes/archive/
    python3 archive_ledger.py list --archive .hermes/archive/
    python3 archive_ledger.py show add-dark-mode --archive .hermes/archive/
    python3 archive_ledger.py list --archive .hermes/archive/ --json
"""

import argparse
import hashlib
import fcntl
import tempfile
import importlib.util
import json
import os
import shutil
import sys
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ARCHIVE_MANIFEST = "manifest.json"


# Processing budgets, not disk quotas or isolation from same-user mutation.
# JSON/text allows existing 5 MiB inputs; binary evidence is streamed.
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_EVIDENCE_FILE_BYTES = 256 * 1024 * 1024
MAX_EVIDENCE_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_EVIDENCE_FILES = 10000
INPUT_ERRORS = (OSError, ValueError, TypeError, KeyError, RecursionError)


@contextmanager
def safe_input_descriptor(path, *, directory=False):
    """Pin every parent; never follow symlinks or block opening a FIFO."""
    path = Path(path)
    if ".." in path.parts:
        raise ValueError("Input path must not contain parent traversal")
    path = Path(os.path.abspath(path))  # lexical, not resolve()
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptors = []
    try:
        parent = os.open(path.anchor, flags | os.O_DIRECTORY)
        descriptors.append(parent)
        for index, component in enumerate(path.parts[1:], 1):
            last = index == len(path.parts) - 1
            fd = os.open(component, flags | (os.O_DIRECTORY if directory or not last else 0), dir_fd=parent)
            descriptors.append(fd)
            parent = fd
        info = os.fstat(parent)
        if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
            raise ValueError("Input must be a regular file" if not directory else "Input must be a directory")
        yield parent
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def _stream_input(path, budget, consume):
    with safe_input_descriptor(path) as fd:
        if os.fstat(fd).st_size > budget:
            raise ValueError("Input processing byte budget exceeded")
        total = 0
        while True:
            chunk = os.read(fd, min(65536, budget - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > budget:
                raise ValueError("Input processing byte budget exceeded")
            consume(chunk)
        if os.fstat(fd).st_size > budget:
            raise ValueError("Input processing byte budget exceeded")
        return total


def read_input_text(path):
    chunks = []
    _stream_input(path, MAX_METADATA_BYTES, chunks.append)
    return b"".join(chunks).decode("utf-8")


def read_input_json(path, expected=dict):
    try:
        data = json.loads(read_input_text(path))
        # Also bound successful parses before later recursive encode/equality.
        pending = [(data, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 100:
                raise ValueError("JSON nesting budget exceeded")
            if isinstance(value, dict):
                pending.extend((v, depth + 1) for v in value.values())
            elif isinstance(value, list):
                pending.extend((v, depth + 1) for v in value)
        if not isinstance(data, expected):
            raise ValueError("JSON root has invalid shape")
        return data
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid JSON encoding or nesting") from exc


def read_manifest(path):
    data = read_input_json(path)
    entries = data.get("entries")
    if not isinstance(entries, list) or not all(
        isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ("change_id", "route", "archived_at"))
        and isinstance(row.get("file_count"), int) and not isinstance(row.get("file_count"), bool)
        for row in entries
    ):
        raise ValueError("Invalid archive manifest entries")
    return data


def evidence_digests(directory):
    root = Path(os.path.abspath(directory))
    rows, total = {}, 0
    def scan_error(exc):
        raise exc
    with safe_input_descriptor(root, directory=True):
        for base, dirs, files in os.walk(root, onerror=scan_error, followlinks=False):
            for name in dirs:
                with safe_input_descriptor(Path(base) / name, directory=True):
                    pass
            for name in files:
                if len(rows) >= MAX_EVIDENCE_FILES:
                    raise ValueError("Evidence file-count budget exceeded")
                path = Path(base) / name
                digest = hashlib.sha256()
                total += _stream_input(path, min(MAX_EVIDENCE_FILE_BYTES, MAX_EVIDENCE_TOTAL_BYTES - total), digest.update)
                rows[path.relative_to(root).as_posix()] = digest.hexdigest()
    return dict(sorted(rows.items()))


def safe_copy_evidence(source, target, relatives):
    total = 0
    for relative in relatives:
        dst = target / "evidence" / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        # Destination is in the fresh private staging directory.
        with dst.open("xb") as output:
            total += _stream_input(source / relative, min(MAX_EVIDENCE_FILE_BYTES, MAX_EVIDENCE_TOTAL_BYTES - total), output.write)


def digest_mapping(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def archive_precheck(route, state, candidate_root):
    from gate_enforcer import check_gates, compute_candidate_fingerprint
    verification = read_input_json(state / "verification.json")
    gate = check_gates(route, state, candidate_root)
    if not gate.get("valid"):
        raise ValueError("Archive gate precheck failed: " + "; ".join(gate.get("errors", [])))
    actual = compute_candidate_fingerprint(candidate_root, state)
    if (not isinstance(verification, dict) or verification.get("candidate_fingerprint") != actual
            or verification.get("verdict") != "SATISFIED"
            or verification.get("status") != "COMPLETE"
            or not verification.get("lane_id")):
        raise ValueError("Archive requires COMPLETE candidate-bound verification and lane_id")
    inputs = verification.get("green_contract_inputs")
    if not isinstance(inputs, dict) or not inputs.get("test_output_path"):
        raise ValueError("Verification needs green_contract_inputs for archive replay")
    # Only this direct check_gates result may reuse its actual, context-bound replay.
    if gate.get("final_green_replay") == {
        "route": route, "candidate_root": str(candidate_root.resolve()),
        "state_dir": str(state.resolve()), "candidate_fingerprint": actual,
        "verification": verification,
    }:
        return actual, verification
    script = Path(__file__).resolve().parents[2] / "final-verification/scripts/green_contract_validator.py"
    spec = importlib.util.spec_from_file_location("archive_green", script)
    if spec is None or spec.loader is None:
        raise ValueError("Green validator loader unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    state = state.resolve()
    def ref(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Green evidence refs must be nonempty state-relative paths")
        relative = Path(value)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Green evidence refs must be state-relative without traversal")
        target = (state / relative).resolve()
        if state not in target.parents or not target.is_file():
            raise ValueError("Green evidence missing or outside state: " + value)
        return str(target)
    from route_contracts import load_route_contracts
    required = load_route_contracts()["routes"][route].get("verification_level") or "L1"
    fast_lane = route == "fast"
    allowed = {"test_output_path", "workspace_evidence", "base_branch", "recovery_ledger_path",
               "regression_baseline", "locale", "xml_path", "tool_guard_path", "regression_check",
               "required", "fast_lane", "candidate_root", "state_dir", "lane_id"}
    if set(inputs) - allowed:
        raise ValueError("Unknown Green inputs: " + ", ".join(sorted(set(inputs) - allowed)))
    for key, expected in (("required", required), ("fast_lane", fast_lane),
                          ("candidate_root", str(candidate_root.resolve())), ("state_dir", str(state)),
                          ("lane_id", verification["lane_id"])):
        if key in inputs and (type(inputs[key]) is not type(expected) or inputs[key] != expected):
            raise ValueError("Green input " + key + " cannot override route/root/state/lane")
    workspace = inputs.get("workspace_evidence", [])
    if not isinstance(workspace, list):
        raise ValueError("Green workspace_evidence must be an array of state-relative refs")
    locale = inputs.get("locale", "en")
    regression_check = inputs.get("regression_check", False)
    base_branch = inputs.get("base_branch", "main")
    if (locale not in ("en", "zh") or type(regression_check) is not bool
            or not isinstance(base_branch, str) or not base_branch.strip()):
        raise ValueError("Invalid Green locale/regression_check/base_branch")
    test_path = ref(inputs["test_output_path"])
    evidence = read_input_json(Path(test_path))
    if not evidence or ("verdict" in evidence and evidence["verdict"] != "SATISFIED"):
        raise ValueError("Green test evidence invalid or explicitly UNSATISFIED")
    guard = inputs.get("tool_guard_path")
    if guard is not None:
        if not isinstance(guard, str) or not guard.strip():
            raise ValueError("Explicit Green tool_guard_path must be nonempty")
        guard = str((state / guard).resolve()) if not Path(guard).is_absolute() else guard
    green = module.evaluate_contract(
        required, test_path, [ref(p) for p in workspace], base_branch,
        ref(inputs["recovery_ledger_path"]) if inputs.get("recovery_ledger_path") is not None else None,
        locale=locale, fast_lane=fast_lane,
        xml_path=ref(inputs["xml_path"]) if inputs.get("xml_path") is not None else None,
        tool_guard_path=guard,
        regression_baseline=ref(inputs["regression_baseline"]) if inputs.get("regression_baseline") is not None else None,
        regression_check=regression_check,
        candidate_root=candidate_root, state_dir=state, lane_id=verification["lane_id"])
    if green["verdict"] != "SATISFIED":
        raise ValueError("Archive green replay failed: " + ", ".join(green["missing"]))
    return actual, verification


def validate_archive_receipt(directory, candidate_fingerprint=None, commit=None):
    """Integrity receipt, not an identity attestation or cryptographic signature."""
    root = Path(os.path.abspath(directory))
    receipt = read_input_json(root / "receipt.json")
    if not isinstance(receipt, dict):
        raise ValueError("Archive receipt must be an object")
    rows = evidence_digests(root / "evidence")
    if (receipt.get("schema_version") != 2 or receipt.get("status") != "verified_archive"
            or not rows or rows != receipt.get("evidence_files")
            or digest_mapping(rows) != receipt.get("evidence_digest")
            or not receipt.get("candidate_fingerprint") or not receipt.get("lane_id")):
        raise ValueError("Archive receipt or evidence digest invalid")
    if candidate_fingerprint and receipt["candidate_fingerprint"] != candidate_fingerprint:
        raise ValueError("Archive receipt candidate mismatch")
    verification = read_input_json(root / "evidence/verification.json")
    if (not isinstance(verification, dict) or verification.get("candidate_fingerprint") != receipt["candidate_fingerprint"]
            or verification.get("lane_id") != receipt["lane_id"]
            or verification.get("status") != "COMPLETE" or verification.get("verdict") != "SATISFIED"):
        raise ValueError("Receipt verification lineage invalid")
    if commit:
        recorded_commit = verification.get("commit")
        if recorded_commit and recorded_commit != commit:
            raise ValueError("Archive evidence does not bind scanned commit")
        if not recorded_commit and not candidate_fingerprint:
            raise ValueError("Pre-commit receipt requires the scanned candidate fingerprint")
    return receipt



def record_change(change_id, route, evidence_dir, archive_dir, notes="", candidate_root=None):
    """Archive a completed change with all its evidence."""
    evidence_path = Path(evidence_dir)
    archive_path = Path(archive_dir)

    if not evidence_path.is_dir():
        return {"error": f"Evidence directory not found: {evidence_dir}"}
    if not change_id or Path(change_id).name != change_id or change_id in (".", ".."):
        return {"error": "change_id must be a single safe path component"}
    evidence_path = Path(os.path.abspath(evidence_path))
    root = Path(candidate_root).resolve() if candidate_root else (
        evidence_path.parent.parent if evidence_path.name == "state" and evidence_path.parent.name == ".hermes" else None)
    try:
        before = evidence_digests(evidence_path)
        if not before or root is None:
            raise ValueError("Non-empty evidence and explicit candidate_root required")
        actual, verification = archive_precheck(route, evidence_path, root)
        if evidence_digests(evidence_path) != before:
            raise ValueError("Evidence changed during archive precheck")
    except INPUT_ERRORS as exc:
        return {"error": str(exc)}

    timestamp = datetime.now(timezone.utc)
    date_prefix = timestamp.strftime("%Y-%m-%d")
    archive_name = f"{date_prefix}-{change_id}"
    target = archive_path / archive_name

    if target.exists():
        return {"error": f"Archive already exists: {target}"}

    # Create archive directory
    published_target = target
    scratch = Path.home() / ".hermes/cache/scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="archive-stage-", dir=scratch))

    # Copy all evidence files
    files_copied = []
    try:
        safe_copy_evidence(evidence_path, target, before)
        files_copied.extend(before)
    except INPUT_ERRORS as exc:
        shutil.rmtree(target, ignore_errors=True)
        return {"error": f"Evidence copy failed: {exc}"}

    from gate_enforcer import compute_candidate_fingerprint
    try:
        if (evidence_digests(target / "evidence") != before
                or evidence_digests(evidence_path) != before
                or compute_candidate_fingerprint(root, evidence_path) != actual):
            raise ValueError("Candidate/evidence changed while copying archive")
        receipt = dict(schema_version=2, status="verified_archive", route=route,
                       candidate_fingerprint=actual, lane_id=verification["lane_id"],
                       evidence_files=before, evidence_digest=digest_mapping(before),
                       verified_at=timestamp.isoformat())
        (target / "receipt.json").write_text(json.dumps(receipt, indent=2))
        validate_archive_receipt(target, actual)
    except INPUT_ERRORS as exc:
        shutil.rmtree(target)
        return {"error": str(exc)}

    # Record manifest
    manifest = {
        "change_id": change_id,
        "route": route,
        "archived_at": timestamp.isoformat(),
        "evidence_dir": str(evidence_path.resolve()),
        "files": sorted(files_copied),
        "file_count": len(files_copied),
        "notes": notes,
    }

    with open(target / "archive-record.md", "w") as f:
        f.write(f"# Archive: {change_id}\n\n")
        f.write(f"**Route:** {route}\n")
        f.write(f"**Archived:** {timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}\n")
        f.write(f"**Evidence:** {len(files_copied)} files\n\n")
        f.write("## Files\n\n")
        for fn in sorted(files_copied):
            f.write(f"- {fn}\n")
        if notes:
            f.write(f"\n## Notes\n\n{notes}\n")

    # Serialize publication and manifest update without putting a lock in candidate.
    lock_name = hashlib.sha256(str(archive_path.resolve()).encode()).hexdigest()
    try:
        with (scratch / ("archive-" + lock_name + ".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if published_target.exists():
                raise ValueError(f"Archive already exists: {published_target}")
            manifest_path = archive_path / ARCHIVE_MANIFEST
            if os.path.lexists(manifest_path):
                read_manifest(manifest_path)
            archive_path.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target), str(published_target))
            target = published_target
            update_manifest(archive_path, change_id, route, timestamp, len(files_copied), notes)
            validate_archive_receipt(target, actual)
    except INPUT_ERRORS as exc:
        shutil.rmtree(target, ignore_errors=True)
        return {"error": str(exc)}

    return {
        "status": "archived",
        "change_id": change_id,
        "archive_path": str(target),
        "files_archived": len(files_copied),
        "timestamp": timestamp.isoformat(),
        "candidate_fingerprint": actual,
        "evidence_digest": receipt["evidence_digest"],
        "receipt_path": str(target / "receipt.json"),
    }


def update_manifest(archive_path, change_id, route, timestamp, file_count, notes):
    """Update the archive manifest with the new entry."""
    manifest_path = archive_path / ARCHIVE_MANIFEST
    if os.path.lexists(manifest_path):
        manifest = read_manifest(manifest_path)
    else:
        manifest = {"entries": []}

    manifest["entries"].append({
        "change_id": change_id,
        "route": route,
        "archived_at": timestamp.isoformat(),
        "file_count": file_count,
        "notes": notes,
    })
    manifest["total_archived"] = len(manifest["entries"])
    manifest["last_updated"] = datetime.now(timezone.utc).isoformat()

    temporary = manifest_path.with_suffix(".json.new")
    with open(temporary, "w") as f:
        json.dump(manifest, f, indent=2, default=str)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, manifest_path)


def list_archives(archive_dir):
    """List all archived changes from the manifest."""
    manifest_path = Path(archive_dir) / ARCHIVE_MANIFEST
    if not os.path.lexists(manifest_path):
        return {"entries": [], "total": 0}

    try:
        manifest = read_manifest(manifest_path)
    except INPUT_ERRORS as exc:
        return {"error": str(exc)}

    return {
        "entries": manifest.get("entries", []),
        "total": len(manifest.get("entries", [])),
        "archive_dir": str(Path(archive_dir).resolve()),
    }


def show_archive(change_id, archive_dir):
    """Show details of a specific archived change."""
    archive_path = Path(archive_dir)
    # Find matching archive directory
    for d in sorted(archive_path.glob(f"*-{change_id}"), reverse=True):
        record_path = d / "archive-record.md"
        if os.path.lexists(record_path):
            try:
                return {"change_id": change_id, "archive_path": str(d), "record": read_input_text(record_path)}
            except INPUT_ERRORS as exc:
                return {"error": str(exc)}

    return {"error": f"Archive not found for: {change_id}"}


def format_list(result):
    """Format archive list for human-readable output."""
    if "error" in result:
        return "Error: " + result["error"]
    if result["total"] == 0:
        return "No archived changes."

    lines = [
        f"{'='*60}",
        f"Archive: {result['archive_dir']}",
        f"Total archived: {result['total']}",
        f"{'='*60}",
        f"{'Change ID':<30} {'Route':<10} {'Files':<8} {'Archived'}",
        f"{'-'*60}",
    ]
    for entry in result["entries"]:
        dt = entry["archived_at"][:19].replace("T", " ")
        lines.append(f"{entry['change_id']:<30} {entry['route']:<10} {entry['file_count']:<8} {dt}")
    return "\n".join(lines)


def format_record(result):
    """Format archive record for human-readable output."""
    if "error" in result:
        return f"Error: {result['error']}"
    return f"Archive: {result['archive_path']}\n\n{result['record']}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Archive Ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    # record
    rec = sub.add_parser("record", help="Archive a completed change")
    rec.add_argument("--change-id", required=True)
    rec.add_argument("--route", required=True, choices=["fast", "exploratory", "investigation", "lean", "full", "hotfix", "ai_release", "audit"])
    rec.add_argument("--evidence", default=".hermes/state/")
    rec.add_argument("--archive", default=".hermes/archive/")
    rec.add_argument("--notes", default="")
    rec.add_argument("--candidate-root", help="Expected source root")
    rec.add_argument("--json", action="store_true")

    # list
    lst = sub.add_parser("list", help="List archived changes")
    lst.add_argument("--archive", default=".hermes/archive/")
    lst.add_argument("--json", action="store_true")

    # show
    shw = sub.add_parser("show", help="Show archive details")
    shw.add_argument("change_id")
    shw.add_argument("--archive", default=".hermes/archive/")
    shw.add_argument("--json", action="store_true")

    args = parser.parse_args()

    if args.command == "record":
        result = record_change(args.change_id, args.route, args.evidence, args.archive, args.notes, args.candidate_root)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
            if "error" in result:
                sys.exit(1)
        else:
            if "error" in result:
                print(f"Error: {result['error']}", file=sys.stderr)
                sys.exit(1)
            print(f"✅ Archived: {result['change_id']}")
            print(f"   Path: {result['archive_path']}")
            print(f"   Files: {result['files_archived']}")
            print(f"   Time: {result['timestamp'][:19]}")

    elif args.command == "list":
        result = list_archives(args.archive)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(format_list(result))
        if "error" in result:
            sys.exit(1)

    elif args.command == "show":
        result = show_archive(args.change_id, args.archive)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
        else:
            print(format_record(result))
        if "error" in result:
            sys.exit(1)
