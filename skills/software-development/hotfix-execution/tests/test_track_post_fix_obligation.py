#!/usr/bin/env python3
"""Tests for hotfix-execution/scripts/track_post_fix_obligation.py (P2 coverage).

Validates the record → list → check → resolve lifecycle and the
watchdog-integration contract: the JSON file this tracker writes must be
consumable by workflow-watchdog.py's overdue-obligation scan (same file
name, same schema, same status vocabulary).
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = PACK_ROOT / "hotfix-execution" / "scripts" / "track_post_fix_obligation.py"
WATCHDOG = PACK_ROOT / "workflow-shared-references" / "scripts" / "workflow-watchdog.py"

PASS = 0
FAIL = 0


def run(args, state_dir):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, "--state-dir", str(state_dir)],
        capture_output=True, text=True,
    )


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name} {detail}")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp)

        # 1. record creates a pending obligation
        r = run(["record", "--incident-id", "INC-T1",
                 "--task", "add regression test for X",
                 "--due", "2026-08-30T00:00:00"], state)
        check("record exits 0", r.returncode == 0, r.stderr)
        check("record JSON status", '"status": "recorded"' in r.stdout, r.stdout)
        f = state / "post_fix_obligations.json"
        check("obligations file created", f.exists())
        data = json.loads(f.read_text())
        check("obligation schema", data[0]["incident_id"] == "INC-T1"
              and data[0]["status"] == "pending"
              and "due" in data[0] and "created_at" in data[0], str(data))

        # 2. list shows it
        r = run(["list"], state)
        check("list exits 0", r.returncode == 0)
        check("list shows INC-T1", "INC-T1" in r.stdout)

        # 3. check reports overdue (due date in the past)
        r = run(["check"], state)
        check("check exits 1 for overdue", r.returncode == 1, str(r.returncode))
        d = json.loads(r.stdout)
        check("check status overdue", d.get("status") == "overdue", r.stdout)
        check("overdue list populated", len(d.get("overdue", [])) == 1)

        # 4. watchdog consumes the same file and flags it (integration contract)
        #    Pass an isolated empty git repo: without --repo, git_log_since
        #    inherits the caller's cwd and would count unrelated commits
        #    (e.g. the pack repo when pytest runs from the pack root).
        git_repo = Path(tmp) / "repo"
        git_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=git_repo, check=True)
        w = subprocess.run(
            [sys.executable, str(WATCHDOG), "--json", "--since", "1 hour ago",
             "--repo", str(git_repo), "--state-dir", str(state)],
            capture_output=True, text=True,
        )
        check("watchdog pure JSON", not w.stdout.startswith(("{", "[")) is False and _is_json(w.stdout), w.stdout[:200])
        if _is_json(w.stdout):
            wd = json.loads(w.stdout)
            check("watchdog flags overdue", wd.get("overdue_obligations_count") == 1, w.stdout[:300])
            check("watchdog clean=false", wd.get("clean") is False)
            check("watchdog exit 1", w.returncode == 1, str(w.returncode))

        # 5. resolve clears it
        r = run(["resolve", "--incident-id", "INC-T1"], state)
        check("resolve exits 0", r.returncode == 0, r.stderr)
        data = json.loads(f.read_text())
        check("status resolved", data[0]["status"] == "resolved", str(data))
        check("resolved_at set", bool(data[0].get("resolved_at")))

        # 6. check passes after resolve
        r = run(["check"], state)
        check("check exits 0 after resolve", r.returncode == 0, str(r.returncode))
        d = json.loads(r.stdout)
        check("check status ok", d.get("status") == "ok", r.stdout)

        # 7. watchdog no longer flags it
        w = subprocess.run(
            [sys.executable, str(WATCHDOG), "--json", "--since", "1 hour ago",
             "--repo", str(git_repo), "--state-dir", str(state)],
            capture_output=True, text=True,
        )
        if _is_json(w.stdout):
            wd = json.loads(w.stdout)
            check("watchdog overdue=0 after resolve", wd.get("overdue_obligations_count") == 0)
            check("watchdog clean after resolve", wd.get("clean") is True)

        # 8. check with no obligations at all → exit 2
        with tempfile.TemporaryDirectory() as tmp2:
            r = run(["check"], Path(tmp2))
            check("check exits 2 when empty", r.returncode == 2, str(r.returncode))

        # 9. corrupt state is fail-closed and never overwritten by record
        corrupt = state / "post_fix_obligations.json"
        corrupt.write_text("{not json")
        before = corrupt.read_text()
        r = run(["record", "--incident-id", "INC-CORRUPT", "--task", "must not write",
                 "--due", "2026-08-30T00:00:00"], state)
        check("record rejects corrupt state", r.returncode == 1, r.stderr)
        check("record preserves corrupt state", corrupt.read_text() == before)
        r = run(["check"], state)
        check("check rejects corrupt state", r.returncode == 1, str(r.returncode))
        if _is_json(r.stdout):
            check("check reports corrupt_state", json.loads(r.stdout).get("status") == "corrupt_state", r.stdout)
        w = subprocess.run(
            [sys.executable, str(WATCHDOG), "--json", "--since", "1 hour ago",
             "--repo", str(git_repo), "--state-dir", str(state)],
            capture_output=True, text=True,
        )
        if _is_json(w.stdout):
            wd = json.loads(w.stdout)
            check("watchdog flags corrupt state", wd.get("post_fix_obligations_corrupt") is True, w.stdout)
            check("watchdog corrupt state is unclean", wd.get("clean") is False, w.stdout)

    print(f"\n{'PASS' if FAIL == 0 else 'FAIL'}: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


def _is_json(s):
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, ValueError):
        return False


if __name__ == "__main__":
    sys.exit(main())
