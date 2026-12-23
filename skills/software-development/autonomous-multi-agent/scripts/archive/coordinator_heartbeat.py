#!/usr/bin/env python3
"""Coordinator heartbeat and auto-handoff trigger.

Multi-agent pipelines rely on a single Coordinator. If the Coordinator session
dies, all in-flight subagents become orphans. This script provides:

  1. HEARTBEAT: Coordinator emits regular liveness signals.
  2. CHECK: Watchdog cron checks if Coordinator is alive by reading recent
     heartbeats from the message bus.
  3. HANDOFF-TRIGGER: When the Coordinator has been silent for too long,
     writes a handoff signal that a backup Coordinator can pick up.

Usage:
  # Coordinator emits a heartbeat (call every 30-60s during execution)
  python3 coordinator_heartbeat.py emit --session-id sess_abc123 --phase "implementing"

  # Watchdog checks Coordinator liveness (cron every 2-5 min)
  python3 coordinator_heartbeat.py check --max-silence 180

  # Force-handoff: mark current Coordinator as dead and signal takeover
  python3 coordinator_heartbeat.py handoff --reason "coordinator session disconnected"

Design:
  - Heartbeats written to .hermes/state/bus/coordinator.jsonl (same bus format)
  - Silence threshold configurable (default 180s = 3 min)
  - Returns non-zero exit when Coordinator is dead (usable by cron alerting)
"""

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

DEFAULT_STATE_DIR = Path.home() / ".hermes" / "state"
BUS_DIR_NAME = "bus"
COORDINATOR_BUS = "coordinator.jsonl"
HANDOFF_SIGNAL = "coordinator_handoff.json"
LOCK_FILE = "coordinator.lock"


def _renew_durable_lease(state_dir: Path, session_id: str, phase: str) -> None:
    """Renew the durable coordinator lock via the lease file.

    This is a lightweight in-process renewal — reads coordinator.lock,
    updates lease_until and last_renewal, writes back.
    Only works if the lock is held by this session_id.
    """
    lock_path = state_dir / LOCK_FILE
    if not lock_path.exists():
        return  # No durable lock to renew

    try:
        lock = json.loads(lock_path.read_text())
    except (json.JSONDecodeError, OSError):
        return

    if lock.get("session_id") != session_id:
        return  # Lock held by different session

    ttl = lock.get("ttl_seconds", 600)
    lock["lease_until"] = (datetime.now(timezone.utc) + timedelta(seconds=ttl)).isoformat()
    lock["last_renewal"] = datetime.now(timezone.utc).isoformat()
    lock["phase"] = phase

    tmp = lock_path.with_suffix(".lock.tmp")
    tmp.write_text(json.dumps(lock, indent=2))
    tmp.replace(lock_path)


def _bus_path(state_dir: Path) -> Path:
    d = state_dir / BUS_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d / COORDINATOR_BUS


def _handoff_path(state_dir: Path) -> Path:
    return state_dir / HANDOFF_SIGNAL


def _get_next_seq(bus_path: Path) -> int:
    if not bus_path.exists():
        return 0
    try:
        with open(bus_path, "rb") as f:
            f.seek(max(0, bus_path.stat().st_size - 4096))
            lines = f.read().decode("utf-8", errors="replace").strip().split("\n")
            if lines and lines[-1]:
                last = json.loads(lines[-1])
                return last.get("seq", -1) + 1
    except (json.JSONDecodeError, OSError):
        pass
    return 0


def cmd_emit(args):
    """Emit a coordinator heartbeat event.

    When --renew-lease is set, also renews the durable coordinator lock
    (coordinator.lock) to prevent the cron watchdog from triggering takeover.
    """
    state_dir = Path(args.state_dir)
    bus_path = _bus_path(state_dir)
    seq = _get_next_seq(bus_path)

    event = {
        "seq": seq,
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": "coordinator.heartbeat",
        "data": {
            "session_id": args.session_id,
            "phase": args.phase,
            "active_tasks": args.active_tasks,
        },
    }

    with open(bus_path, "a") as f:
        f.write(json.dumps(event) + "\n")

    if not args.quiet:
        print(f"[coordinator] heartbeat seq={seq} session={args.session_id} phase={args.phase}")

    # Also renew the durable lease if requested
    if args.renew_lease:
        try:
            _renew_durable_lease(state_dir, args.session_id, args.phase)
        except Exception as e:
            print(f"[coordinator] WARNING: lease renewal failed: {e}", file=sys.stderr)


def _read_last_heartbeat(state_dir: Path) -> dict | None:
    """Read the most recent coordinator heartbeat. Returns None if none found."""
    bus_path = _bus_path(state_dir)
    if not bus_path.exists():
        return None

    # Read last N lines efficiently
    try:
        with open(bus_path, "rb") as f:
            f.seek(max(0, bus_path.stat().st_size - 8192))
            lines = f.read().decode("utf-8", errors="replace").strip().split("\n")
    except OSError:
        return None

    # Walk backward to find last heartbeat
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            if event.get("event") == "coordinator.heartbeat":
                return event
        except json.JSONDecodeError:
            continue

    return None


def _get_in_flight_tasks(state_dir: Path) -> list[str]:
    """Get in-flight tasks — tries store first, falls back to flat JSON files."""
    # Try state_store (v3.5.0+)
    store_db = state_dir / "store.db"
    if store_db.exists():
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from state_store import SQLiteBackend
            store = SQLiteBackend(str(store_db))
            all_tasks = store.tasks_all()
            in_flight = [t["task_id"] for t in all_tasks
                         if t["status"] not in ("COMPLETE", "complete", "done", "DONE", "FAILED", "failed")]
            if in_flight:
                return in_flight
        except Exception:
            pass  # Fall through to flat files

    # Legacy flat JSON files
    tasks_dir = state_dir / "tasks"
    in_flight = []
    if tasks_dir.exists():
        for f in tasks_dir.glob("*.json"):
            if f.name.endswith("_checkpoint.json"):
                continue
            try:
                data = json.loads(f.read_text())
                if data.get("status") not in ("complete", "done", "DONE", "failed"):
                    in_flight.append(f.stem)
            except (json.JSONDecodeError, OSError):
                pass
    return in_flight


def cmd_check(args):
    """Check if Coordinator is alive. Returns 0 if alive, 1 if dead."""
    state_dir = Path(args.state_dir)
    last_hb = _read_last_heartbeat(state_dir)

    if not last_hb:
        print("NO HEARTBEAT: Coordinator has never emitted a heartbeat.")
        print("  → This may be a fresh pipeline — no action needed.")
        return 0

    hb_ts = last_hb.get("ts", "")
    session_id = last_hb.get("data", {}).get("session_id", "unknown")
    phase = last_hb.get("data", {}).get("phase", "unknown")

    try:
        ts = datetime.fromisoformat(hb_ts)
        silence = (datetime.now(timezone.utc) - ts).total_seconds()
    except ValueError:
        print(f"ERROR: Could not parse heartbeat timestamp: {hb_ts}")
        return 2

    max_silence = args.max_silence

    if silence > max_silence:
        hours = silence / 3600
        mins = silence / 60
        print(f"\n💀 COORDINATOR DEAD — last heartbeat {mins:.1f}m ago (threshold: {max_silence}s)")
        print(f"  Session: {session_id}")
        print(f"  Last phase: {phase}")
        print(f"  Silence: {silence:.0f}s")

        # Check if there are in-flight tasks (store-aware)
        in_flight = _get_in_flight_tasks(state_dir)

        if in_flight:
            print(f"  In-flight tasks: {', '.join(in_flight)}")
            print(f"  → Handoff needed! Run: coordinator_heartbeat.py handoff")

        # Write handoff signal if auto-handoff enabled
        if args.auto_handoff:
            handoff_data = {
                "trigger": "heartbeat_timeout",
                "last_heartbeat": hb_ts,
                "silence_sec": silence,
                "coordinator_session_id": session_id,
                "detected_at": datetime.now(timezone.utc).isoformat(),
                "in_flight_tasks": in_flight,
            }
            hp = _handoff_path(state_dir)
            hp.write_text(json.dumps(handoff_data, indent=2))
            print(f"  🔄 Auto-handoff signal written to {hp}")

        # Auto-takeover via durable_coordinator
        if args.auto_takeover:
            import subprocess
            script_dir = Path(__file__).resolve().parent
            dc_path = script_dir / "durable_coordinator.py"
            if dc_path.exists():
                print(f"  🔄 Delegating takeover to durable_coordinator.py ...")
                result = subprocess.run(
                    [sys.executable, str(dc_path), "--state-dir", str(state_dir),
                     "takeover", "--max-silence", str(args.max_silence), "--verbose"],
                    capture_output=True, text=True
                )
                print(result.stdout)
                if result.returncode != 0:
                    print(f"  ⚠️  Takeover exited with code {result.returncode}")
                    if result.stderr:
                        print(f"  stderr: {result.stderr}")

        return 1

    if args.verbose:
        print(f"✅ Coordinator alive — last heartbeat {silence:.0f}s ago (session={session_id}, phase={phase})")

    return 0


def cmd_handoff(args):
    """Force a coordinator handoff — mark Coordinator as dead."""
    state_dir = Path(args.state_dir)
    hp = _handoff_path(state_dir)

    handoff_data = {
        "trigger": args.reason or "manual_handoff",
        "detected_at": datetime.now(timezone.utc).isoformat(),
        "note": "Backup coordinator should load plan.json and follow coordinator-handoff-protocol.md",
    }

    # Also read the last heartbeat for context
    last_hb = _read_last_heartbeat(state_dir)
    if last_hb:
        handoff_data["last_heartbeat"] = last_hb.get("ts")
        handoff_data["coordinator_session_id"] = last_hb.get("data", {}).get("session_id", "unknown")

    hp.write_text(json.dumps(handoff_data, indent=2))
    print(f"🔄 Handoff signal written to {hp}")
    print(f"  → Backup coordinator can now resume using coordinator-handoff-protocol.md")


def main():
    parser = argparse.ArgumentParser(description="Coordinator heartbeat and auto-handoff trigger")
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))

    sub = parser.add_subparsers(dest="command")

    # emit
    p_emit = sub.add_parser("emit", help="Emit coordinator heartbeat")
    p_emit.add_argument("--session-id", required=True)
    p_emit.add_argument("--phase", default="orchestrating")
    p_emit.add_argument("--active-tasks", type=int, default=0)
    p_emit.add_argument("--quiet", action="store_true")
    p_emit.add_argument("--renew-lease", action="store_true",
                        help="Also renew the durable coordinator lock (coordinator.lock)")

    # check
    p_check = sub.add_parser("check", help="Check coordinator liveness")
    p_check.add_argument("--max-silence", type=int, default=180, help="Seconds of silence before declaring dead")
    p_check.add_argument("--auto-handoff", action="store_true", help="Auto-write handoff signal when dead")
    p_check.add_argument("--auto-takeover", action="store_true",
                         help="Delegate to durable_coordinator.py takeover when dead (v3.4.2+)")
    p_check.add_argument("--verbose", "-v", action="store_true")

    # handoff
    p_handoff = sub.add_parser("handoff", help="Force coordinator handoff")
    p_handoff.add_argument("--reason", help="Reason for handoff")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 1

    return {"emit": cmd_emit, "check": cmd_check, "handoff": cmd_handoff}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
