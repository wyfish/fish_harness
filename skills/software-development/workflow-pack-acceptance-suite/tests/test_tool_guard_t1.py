from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
GUARD = PACK / "scripts" / "tool-guard.py"
LANE_EVENT = PACK / "workflow-shared-references" / "scripts" / "lane_event.py"
WATCHDOG = PACK / "workflow-shared-references" / "scripts" / "workflow-watchdog.py"


def load_watchdog():
    spec = importlib.util.spec_from_file_location("workflow_watchdog_test", WATCHDOG)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], text=True, capture_output=True, check=False)


def test_tool_guard_accepts_all_canonical_routes_and_binds_task(tmp_path: Path) -> None:
    (tmp_path / ".hermes" / "state").mkdir(parents=True)
    for route in ("investigation", "audit"):
        engaged = run(GUARD, "engage", "--route", route, "--task", "task-a", "--cwd", str(tmp_path))
        assert engaged.returncode == 0, engaged.stderr
        nonce = engaged.stdout.strip().split("=", 1)[1]
        mismatch = run(GUARD, "record", "--route", route, "--task", "task-b", "--cwd", str(tmp_path), "--router-nonce", nonce)
        assert mismatch.returncode == 1
        assert "task mismatch" in mismatch.stdout
        engaged = run(GUARD, "engage", "--route", route, "--task", "task-a", "--cwd", str(tmp_path))
        nonce = engaged.stdout.strip().split("=", 1)[1]
        recorded = run(GUARD, "record", "--route", route, "--task", "task-a", "--cwd", str(tmp_path), "--router-nonce", nonce)
        assert recorded.returncode == 0, recorded.stdout


def test_lane_event_accepts_all_eight_routes(tmp_path: Path) -> None:
    for route in ("fast", "exploratory", "investigation", "lean", "full", "hotfix", "ai_release", "audit"):
        path = tmp_path / f"{route}.json"
        path.write_text(json.dumps({"event": "lane.started", "route": route, "lane_id": "T1", "timestamp": "2026-09-11T00:00:00Z"}))
        result = run(LANE_EVENT, "validate", str(path))
        assert result.returncode == 0, result.stdout


def test_watchdog_fails_closed_when_obligations_root_is_an_object(tmp_path: Path, monkeypatch) -> None:
    state = tmp_path / ".hermes" / "state"
    state.mkdir(parents=True)
    (state / "post_fix_obligations.json").write_text(json.dumps({"status": "resolved"}))
    watchdog = load_watchdog()
    monkeypatch.setattr(watchdog, "git_log_since", lambda since, repo: [])
    result = watchdog.run_watchdog(state, since="2026-09-11T00:00:00+00:00", repo=tmp_path)
    assert result["post_fix_obligations_corrupt"] is True
    assert result["clean"] is False
