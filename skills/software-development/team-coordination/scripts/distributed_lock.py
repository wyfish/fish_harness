#!/usr/bin/env python3
from __future__ import annotations
"""Distributed advisory lock with TTL for multi-developer coordination.

Provides file-based locking with automatic expiry to prevent stale locks
from blocking the pipeline indefinitely. Designed for the team-coordination
skill's parallel workstream management.

Usage:
    # Acquire a lock
    python3 distributed_lock.py acquire --resource src/auth/login.py --owner @alice --ttl 3600

    # Release a lock
    python3 distributed_lock.py release --resource src/auth/login.py --owner @alice

    # Check lock status
    python3 distributed_lock.py status --resource src/auth/login.py

    # List all active locks
    python3 distributed_lock.py list

    # Clean expired locks
    python3 distributed_lock.py cleanup

Lock files are stored in .hermes/state/locks/ by default.
Each lock file is JSON with: resource, owner, acquired_at, ttl_seconds, reason.
"""

import json
import os
import sys
import time
from pathlib import Path

LOCK_DIR = Path(".hermes/state/locks")


def _ensure_lock_dir() -> None:
    LOCK_DIR.mkdir(parents=True, exist_ok=True)


def _lock_path(resource: str) -> Path:
    """Convert resource name to a safe lock file path."""
    safe = resource.replace("/", "_").replace("\\", "_").replace(":", "_")
    return LOCK_DIR / f"{safe}.lock"


def _read_lock(resource: str) -> dict | None:
    """Read a lock file, returning None if missing or expired."""
    path = _lock_path(resource)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        age = time.time() - data.get("acquired_at", 0)
        ttl = data.get("ttl_seconds", 3600)
        if age > ttl:
            path.unlink(missing_ok=True)
            return None
        data["_age_seconds"] = int(age)
        data["_remaining_seconds"] = int(ttl - age)
        return data
    except (json.JSONDecodeError, KeyError):
        path.unlink(missing_ok=True)
        return None


def cmd_acquire(resource: str, owner: str, ttl: int = 3600, reason: str = "") -> None:
    """Acquire a lock on a resource."""
    _ensure_lock_dir()
    existing = _read_lock(resource)
    if existing:
        print(f"LOCKED: '{resource}' is held by {existing['owner']} "
              f"(remaining: {existing['_remaining_seconds']}s, "
              f"reason: {existing.get('reason', 'none')})")
        sys.exit(1)

    lock_data = {
        "resource": resource,
        "owner": owner,
        "acquired_at": time.time(),
        "ttl_seconds": ttl,
        "reason": reason,
    }
    _lock_path(resource).write_text(json.dumps(lock_data, indent=2))
    print(f"ACQUIRED: '{resource}' locked by {owner} (TTL: {ttl}s)")


def cmd_release(resource: str, owner: str, force: bool = False) -> None:
    """Release a lock. Only the owner (or --force) can release."""
    existing = _read_lock(resource)
    if not existing:
        print(f"FREE: '{resource}' is not locked")
        return

    if not force and existing["owner"] != owner:
        print(f"DENIED: '{resource}' is held by {existing['owner']}, not {owner}. "
              "Use --force to override.")
        sys.exit(1)

    _lock_path(resource).unlink(missing_ok=True)
    print(f"RELEASED: '{resource}' (was held by {existing['owner']})")


def cmd_status(resource: str) -> None:
    """Check lock status for a resource."""
    existing = _read_lock(resource)
    if not existing:
        print(f"FREE: '{resource}' is available")
        return

    print(f"LOCKED: '{resource}'")
    print(f"  Owner:      {existing['owner']}")
    print(f"  Acquired:   {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(existing['acquired_at']))}")
    print(f"  Age:        {existing['_age_seconds']}s")
    print(f"  Remaining:  {existing['_remaining_seconds']}s")
    print(f"  Reason:     {existing.get('reason', '(none)')}")


def cmd_list() -> None:
    """List all active locks."""
    _ensure_lock_dir()
    locks = []
    for f in sorted(LOCK_DIR.glob("*.lock")):
        data = _read_lock(f.stem.replace(".lock", "").replace("_", "/", 1))
        if data:
            locks.append(data)

    if not locks:
        print("No active locks")
        return

    print(f"{'RESOURCE':<40} {'OWNER':<15} {'AGE':>8} {'REMAIN':>8}  REASON")
    print("-" * 95)
    for lk in sorted(locks, key=lambda x: x["resource"]):
        print(f"{lk['resource']:<40} {lk['owner']:<15} "
              f"{str(lk['_age_seconds']) + 's':>8} "
              f"{str(lk['_remaining_seconds']) + 's':>8}  "
              f"{lk.get('reason', '')}")


def cmd_cleanup() -> None:
    """Remove expired lock files."""
    _ensure_lock_dir()
    cleaned = 0
    for f in LOCK_DIR.glob("*.lock"):
        try:
            data = json.loads(f.read_text())
            age = time.time() - data.get("acquired_at", 0)
            if age > data.get("ttl_seconds", 3600):
                f.unlink()
                cleaned += 1
        except (json.JSONDecodeError, KeyError):
            f.unlink()
            cleaned += 1
    print(f"Cleaned {cleaned} expired lock(s)")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Distributed advisory lock for multi-developer coordination"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_acq = sub.add_parser("acquire", help="Acquire a lock")
    p_acq.add_argument("--resource", required=True)
    p_acq.add_argument("--owner", required=True)
    p_acq.add_argument("--ttl", type=int, default=3600, help="TTL in seconds (default: 3600)")
    p_acq.add_argument("--reason", default="")

    p_rel = sub.add_parser("release", help="Release a lock")
    p_rel.add_argument("--resource", required=True)
    p_rel.add_argument("--owner", required=True)
    p_rel.add_argument("--force", action="store_true")

    p_stat = sub.add_parser("status", help="Check lock status")
    p_stat.add_argument("--resource", required=True)

    sub.add_parser("list", help="List all active locks")
    sub.add_parser("cleanup", help="Remove expired locks")

    args = parser.parse_args()

    if args.command == "acquire":
        cmd_acquire(args.resource, args.owner, args.ttl, args.reason)
    elif args.command == "release":
        cmd_release(args.resource, args.owner, args.force)
    elif args.command == "status":
        cmd_status(args.resource)
    elif args.command == "list":
        cmd_list()
    elif args.command == "cleanup":
        cmd_cleanup()


if __name__ == "__main__":
    main()
