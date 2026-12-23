#!/usr/bin/env python3
"""Recovery Ledger Executor — Structured recovery attempt tracking.

Called when a lane.blocked event fires with a recognized fault class.
Writes a structured ledger entry and returns the recovery result.

Usage:
    python3 recovery_ledger.py --scenario stale_review --attempt 1 --max-attempts 1 \\
        [--step diff_reviewed_vs_current] [--step rerun_dual_review] \\
        [--state recovered] [--evidence "Re-ran review on changed surface, PASS"]

Output (JSON):
    {"scenario": "stale_review", "attempt": 1, "max_attempts": 1,
     "state": "recovered", "steps_taken": [...], "result": "recovered",
     "evidence": "...", "ledger_path": "/path/to/recovery_ledger.jsonl"}
"""

import argparse
import json
import fcntl
import hashlib
import math
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from datetime import datetime


DEFAULT_LEDGER = Path.home() / ".hermes" / "state" / "recovery_ledger.jsonl"
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024


def _read_bounded(path, label):
    """Read a regular inode via a no-follow, descriptor-relative path walk.

    Each parent is pinned before opening its child. Replacement by a symlink
    fails; renaming an already opened parent does not redirect its descriptor.
    This is not isolation from same-user mutation of an inode or a disk quota.
    All inputs, including the ledger, use this guard. Do not resolve symlinks
    before calling it. The limit+1 read and final fstat also detect size growth.
    """
    path = Path(path)
    if ".." in path.parts:
        raise ValueError("Recovery input path must not contain parent traversal")
    path = Path(os.path.abspath(path))  # lexical only; never Path.resolve()
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptors = []
    try:
        parent = os.open(path.anchor, flags | os.O_DIRECTORY)
        descriptors.append(parent)
        for component in path.parts[1:-1]:
            parent = os.open(component, flags | os.O_DIRECTORY, dir_fd=parent)
            descriptors.append(parent)
        if len(path.parts) < 2:
            raise ValueError(f"Recovery {label} input must be a regular file")
        fd = os.open(path.name, flags, dir_fd=parent)
        descriptors.append(fd)
        initial = os.fstat(fd)
        if not stat.S_ISREG(initial.st_mode):
            raise ValueError(f"Recovery {label} input must be a regular file")
        if initial.st_size > MAX_EVIDENCE_BYTES:
            raise ValueError(f"Recovery {label} input limit exceeded (4 MiB)")
        chunks = []
        remaining = MAX_EVIDENCE_BYTES + 1
        while remaining:
            chunk = os.read(fd, min(remaining, 65536))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        content = b"".join(chunks)
        if (len(content) > MAX_EVIDENCE_BYTES
                or os.fstat(fd).st_size > MAX_EVIDENCE_BYTES):
            raise ValueError(f"Recovery {label} input limit exceeded (4 MiB)")
        return content
    except OSError as exc:
        raise ValueError(f"Recovery {label} input must be a readable regular file with no symlink components") from exc
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def _check_inline_bound(output):
    if not isinstance(output, str):
        return
    # Count UTF-8 bytes in small chunks; do not encode an unbounded string.
    size = 0
    if len(output) > MAX_EVIDENCE_BYTES:
        raise ValueError("Recovery inline output input limit exceeded (4 MiB)")
    for offset in range(0, len(output), 65536):
        size += len(output[offset:offset + 65536].encode("utf-8"))
        if size > MAX_EVIDENCE_BYTES:
            raise ValueError("Recovery inline output input limit exceeded (4 MiB)")


def _state_reference(state, ref):
    """Validate lexical containment only; _read_bounded binds it to descriptors."""
    if (not isinstance(ref, str) or not ref or "\x00" in ref
            or Path(ref).is_absolute() or ".." in Path(ref).parts
            or not Path(ref).parts):
        raise ValueError("Recovery references must be state-relative")
    return Path(state) / ref


def _execution_evidence(data, lane_id, actual, root, state):
    """Preflight all records before executing any caller-supplied argv.

    cwd must resolve to the actual candidate root, not a claimed alternate root.
    This is local command replay, NOT a sandbox or platform identity attestation.
    """
    if (not isinstance(data, dict) or data.get("candidate_fingerprint") != actual
            or data.get("lane_id") != lane_id or type(data.get("exit_code")) is not int
            or data["exit_code"] != 0):
        raise ValueError("Recovery requires explicit successful lane/candidate evidence")
    command = data.get("command")
    if not (isinstance(command, list) and command
            and all(isinstance(arg, str) and arg.strip() and "\x00" not in arg for arg in command)):
        raise ValueError("Recovery command must be a nonempty argv list")
    cwd = data.get("cwd")
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or Path(cwd).resolve() != root or not root.is_dir():
        raise ValueError("Recovery command cwd must match actual candidate root")
    for key, expected in (("candidate_root", root), ("state_dir", state)):
        if key in data and (not isinstance(data[key], str) or Path(data[key]).resolve() != expected):
            raise ValueError(f"Recovery {key} differs from actual context")
    timeout = data.get("timeout_seconds", 30)
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("Recovery timeout_seconds must be finite and within (0, 60]")
    normalization = data.get("output_normalization")
    if normalization not in (None, "runner-elapsed-v1"):
        raise ValueError("Unknown recovery output normalization")
    output = data.get("output")
    _check_inline_bound(output)
    if "output_ref" in data:
        content = _read_bounded(_state_reference(state, data["output_ref"]), "output artifact")
        if data.get("output_sha256") != hashlib.sha256(content).hexdigest():
            raise ValueError("Recovery output artifact hash mismatch")
        artifact_output = content.decode("utf-8", "replace")
        if output is not None and output != artifact_output:
            raise ValueError("Recovery inline output differs from output artifact")
        output = artifact_output
    if not isinstance(output, str) or len(output.strip()) < 10:
        raise ValueError("Recovery requires substantive captured output or output_ref/hash")
    return command, output, normalization, timeout


def _outputs_match(captured, replayed, normalization):
    """Compare stdout+stderr with outer whitespace stripped; default exact text.

    Only opt-in runner-elapsed-v1 removes elapsed durations on unittest's Ran
    line and pytest's final summary. Counts, statuses and all other text remain.
    """
    def normalize(output):
        if normalization == "runner-elapsed-v1":
            output = re.sub(r"(?m)^(Ran \d+ tests? in )\d+(?:\.\d+)?(s)$", r"\1<elapsed>\2", output)
            output = re.sub(r"(?m)^((?:=+ )?(?:\d+ (?:passed|failed|skipped|errors?|warnings?|xfailed|xpassed|deselected)(?:, )?)+ in )\d+(?:\.\d+)?(s(?: =+)?[ \t]*)$", r"\1<elapsed>\2", output)
        return output.strip()
    return normalize(captured) == normalize(replayed)


def _replay(command, root, timeout):
    """Bound time and output; kill the whole local process group on timeout.

    No shell expansion, inherited stdin or unbounded pipe communicate. Separate
    streams preserve the established captured stdout+stderr comparison order.
    """
    scratch = Path.home() / ".hermes/cache/scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryFile(dir=scratch) as stdout, tempfile.TemporaryFile(dir=scratch) as stderr:
            proc = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, start_new_session=True)
            try:
                deadline = time.monotonic() + timeout
                while proc.poll() is None:
                    if time.monotonic() >= deadline:
                        raise ValueError("Recovery replay timeout")
                    if os.fstat(stdout.fileno()).st_size + os.fstat(stderr.fileno()).st_size > MAX_EVIDENCE_BYTES:
                        raise ValueError("Recovery replay output limit exceeded")
                    time.sleep(0.01)
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            if proc.returncode != 0:
                raise ValueError(f"Recovery replay failed (exit {proc.returncode})")
            stdout.seek(0); stderr.seek(0)
            output = stdout.read(MAX_EVIDENCE_BYTES + 1) + stderr.read(MAX_EVIDENCE_BYTES + 1)
            if len(output) > MAX_EVIDENCE_BYTES:
                raise ValueError("Recovery replay output limit exceeded")
            return output.decode("utf-8", "replace")
    except (OSError, ValueError) as exc:
        raise ValueError(f"Recovery replay rejected: {exc}") from exc


def validate_recovery_ledger(ledger_path, candidate_root=None, state_dir=None, lane_id=None):
    """Legacy JSONL remains readable, but cannot establish a recovered gate."""
    from gate_enforcer import compute_candidate_fingerprint
    path = Path(ledger_path)
    state = Path(os.path.abspath(state_dir or path.parent))
    root = Path(candidate_root).resolve() if candidate_root else (
        state.parent.parent if state.name == "state" and state.parent.name == ".hermes" else None)
    if root is None:
        raise ValueError("Recovery validation needs candidate_root and state_dir")
    actual = compute_candidate_fingerprint(root, state)
    rows = []
    for number, line in enumerate(_read_bounded(path, "ledger").decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"Corrupt recovery JSONL line {number}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"Recovery line {number} must be an object")
        rows.append(row)
    if not rows:
        raise ValueError("Recovery ledger is empty")
    latest = {}
    for row in rows:
        if row.get("schema_version") != 2:
            raise ValueError("Legacy recovery entry needs explicit lane/candidate/evidence migration")
        for key in ("lane_id", "scenario"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"Recovery {key} must be a nonempty string")
        if row.get("candidate_fingerprint") != actual:
            raise ValueError("Recovery lane/candidate is missing or stale")
        if lane_id and row["lane_id"] != lane_id:
            raise ValueError("Recovery entry belongs to a different lane")
        latest[(row["lane_id"], row.get("scenario"))] = row
    executions = []
    for row in latest.values():
        if row.get("state") not in ("recovered", "not_needed"):
            raise ValueError("Unresolved recovery attempt")
        refs = row.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            raise ValueError("Recovery requires resolvable candidate evidence references")
        for ref in refs:
            data = json.loads(_read_bounded(_state_reference(state, ref), "JSON evidence"))
            executions.append(_execution_evidence(data, row["lane_id"], actual, root, state))
    # No cache or caller-asserted exit code can suppress replay.
    for command, output, normalization, timeout in executions:
        if compute_candidate_fingerprint(root, state) != actual:
            raise ValueError("Recovery candidate changed before replay")
        replayed = _replay(command, root, timeout)
        if compute_candidate_fingerprint(root, state) != actual:
            raise ValueError("Recovery candidate changed during replay")
        if not _outputs_match(output, replayed, normalization):
            raise ValueError("Recovery replay output differs from captured evidence")
    return rows


def append_ledger(entry, ledger_path):
    """Append a recovery entry to the ledger file."""
    ledger_path = Path(ledger_path)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger_path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())
        fcntl.flock(f, fcntl.LOCK_UN)


def main():
    parser = argparse.ArgumentParser(description="Recovery Ledger Executor")
    parser.add_argument("--scenario", required=True,
                        choices=["stale_approval", "stale_review", "packet_stale",
                                 "evidence_missing", "branch_stale", "provider_failure",
                                 "environment_broken"])
    parser.add_argument("--attempt", type=int, required=True, help="Attempt number (1-based)")
    parser.add_argument("--max-attempts", type=int, required=True, help="Maximum allowed attempts")
    parser.add_argument("--step", action="append", dest="steps",
                        help="Step executed (repeatable)")
    parser.add_argument("--state", required=True,
                        choices=["attempted", "recovered", "partial", "failed", "escalated", "not_needed"])
    parser.add_argument("--evidence", default="", help="What changed / output collected")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER),
                        help="Path to recovery ledger file")
    parser.add_argument("--lane-id", required=True)
    parser.add_argument("--candidate-fingerprint", required=True)
    parser.add_argument("--evidence-ref", action="append", default=[])
    args = parser.parse_args()
    if args.attempt < 1 or args.max_attempts < args.attempt:
        parser.error("attempt must be within 1..max-attempts")

    steps_taken = args.steps or []
    result = args.state if args.state != "attempted" else "pending"
    if args.state == "failed":
        result = "escalation" if args.attempt >= args.max_attempts else "pending"

    entry = {
        "schema_version": 2,
        "lane_id": args.lane_id,
        "candidate_fingerprint": args.candidate_fingerprint,
        "evidence_refs": args.evidence_ref,
        "scenario": args.scenario,
        "attempt": args.attempt,
        "max_attempts": args.max_attempts,
        "state": args.state,
        "steps_taken": steps_taken,
        "result": result,
        "evidence": args.evidence,
        "started_at": datetime.utcnow().isoformat() + "Z",
    }

    append_ledger(entry, args.ledger)

    output = {**entry, "ledger_path": args.ledger}
    print(json.dumps(output, indent=2))
    sys.exit(0 if result in ("recovered", "partial", "not_needed") else 1)


if __name__ == "__main__":
    main()