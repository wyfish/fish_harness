"""Regression tests for the slim commit gate (fail-closed semantics)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


PACK = Path(__file__).resolve().parents[2]
SLIM = PACK / "scripts/precommit-slim.py"
ENFORCER = PACK / "workflow-shared-references/scripts/gate_enforcer.py"


def load_slim():
    spec = importlib.util.spec_from_file_location("precommit_slim_under_test", SLIM)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src/app.py").write_text("print('hi')\n")
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "test")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    (repo / ".hermes/state").mkdir(parents=True)
    return repo


def prod_record(state: Path, checked_at: str, *, evidence: str = "curl -> 200") -> None:
    (state / "prod-verification.json").write_text(json.dumps(
        {"checked_at": checked_at, "checks": [{"name": "endpoint", "evidence": evidence}]}))


def build_record(state: Path, output_ref: str) -> None:
    (state / "build-evidence.json").write_text(json.dumps(
        {"command": ["npm", "run", "build"], "exit_code": 0, "output_ref": output_ref}))


def test_unknown_change_surface_fails_closed(tmp_path: Path) -> None:
    """git 给不出改动列表时必须 FAIL，不能退化成『改动 0 个文件』。"""
    slim = load_slim()
    root = tmp_path / "not-a-repo"
    root.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    (state / "test-results.xml").write_text("<testsuite/>\n")
    result = slim.run(root, state, PACK)
    assert result["valid"] is False
    assert result["checks"][0]["check"] == "改动面"


def test_naive_checked_at_fails_instead_of_crashing(tmp_path: Path) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    prod_record(state, "2026-11-25 13:30:00")
    ok, detail = slim.check_prod(state)
    assert ok is False
    assert "时区" in detail


def test_future_checked_at_is_not_fresh(tmp_path: Path) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    prod_record(state, "2099-01-01T00:00:00+00:00")
    ok, detail = slim.check_prod(state)
    assert ok is False
    assert "未来" in detail


def test_prod_age_window(tmp_path: Path) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    prod_record(state, (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat())
    assert slim.check_prod(state)[0] is False
    prod_record(state, datetime.now(timezone.utc).isoformat())
    assert slim.check_prod(state)[0] is True


@pytest.mark.parametrize("output_ref", ["../outside.log", "/etc/hosts", ""])
def test_build_output_ref_must_stay_inside_state(tmp_path: Path, output_ref: str) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    (tmp_path / "outside.log").write_text("build ok\n")
    build_record(state, output_ref)
    ok, detail = slim.check_build(tmp_path, state, [])
    assert ok is False
    assert "output_ref" in detail


def test_deleted_frontend_source_does_not_crash(tmp_path: Path) -> None:
    slim = load_slim()
    repo = make_repo(tmp_path)
    (repo / "frontend/src").mkdir(parents=True)
    (repo / "frontend/dist").mkdir(parents=True)
    (repo / "frontend/src/only.js").write_text("export const a = 1;\n")
    (repo / "frontend/dist/index.html").write_text("<html></html>\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "frontend")
    state = repo / ".hermes/state"
    build_record(state, "build.log")
    (state / "build.log").write_text("ENFORCE_OK\n")
    (repo / "frontend/src/only.js").unlink()
    ok, _detail = slim.check_build(repo, state, ["frontend/src/only.js"])
    assert ok is True


def test_notes_accept_any_compliant_candidate(tmp_path: Path) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    (state / "commit-notes.md").write_text("短\n说明\n")
    (state / "spec-lite.md").write_text("改了什么\n怎么验的\n回滚：revert 该提交\n")
    ok, detail = slim.check_notes(state)
    assert ok is True
    assert detail.startswith("spec-lite.md")


def test_state_dir_is_not_counted_as_change(tmp_path: Path) -> None:
    slim = load_slim()
    repo = make_repo(tmp_path)
    state = repo / ".hermes/state"
    (state / "test-results.xml").write_text("<testsuite/>\n")
    (repo / "src/app.py").write_text("print('changed')\n")
    changed = slim._changed_files(repo, state)
    assert changed == ["src/app.py"]


def test_route_file_limits_are_read_from_entry() -> None:
    """三个上限当前都在 route 的 entry 里；解析器同时兼容路由级键，不得漏读。"""
    slim = load_slim()
    assert slim._route_limits(PACK, "fast").get("max_files") == 3
    assert slim._route_limits(PACK, "lean").get("max_files") == 15
    assert slim._route_limits(PACK, "exploratory").get("max_files") == 10


def test_nested_forbidden_names_are_caught(tmp_path: Path) -> None:
    """禁止面按文件名匹配：frontend/.env 这类嵌套路径同样要拦。"""
    slim = load_slim()
    assert slim._forbidden_touched(["frontend/.env", "src/app.py"]) == ["frontend/.env"]


def test_tests_json_output_ref_must_stay_inside_state(tmp_path: Path) -> None:
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    (state / "test-results.xml").write_text("<testsuite/>\n")
    (tmp_path / "outside.log").write_text("tests ok\n")
    (state / "tests.json").write_text(json.dumps(
        {"command": [["python3.11", "-m", "pytest"]], "exit_code": 0, "output_ref": "../outside.log"}))
    ok, detail = slim.check_tests(state, 0.0)
    assert ok is False
    assert "output_ref" in detail


def test_enforcer_slim_branch_reports_check_rows(tmp_path: Path) -> None:
    """slim marker 命中时输出五关结论；缺授权也只 FAIL，不能 traceback。"""
    repo = make_repo(tmp_path)
    state = repo / ".hermes/state"
    (state / "precommit-mode.json").write_text(json.dumps({"mode": "slim"}))
    (state / "test-results.xml").write_text("<testsuite/>\n")
    result = subprocess.run(
        ["python3.11", str(ENFORCER), "--state-dir", str(state), "--candidate-root", str(repo)],
        capture_output=True, text=True)
    assert "Traceback" not in result.stdout + result.stderr
    assert "授权范围" in result.stdout
    assert result.returncode == 1


def test_full_route_must_not_be_reduced_to_slim(tmp_path: Path) -> None:
    """full 路由要求 design/plan/reviews/TDD；slim 五关不能替代 full gate。"""
    slim = load_slim()
    repo = make_repo(tmp_path)
    state = repo / ".hermes/state"
    (state / "lane_event.json").write_text(json.dumps({"route": "full"}))
    ok, detail = slim.check_route_policy(state)
    assert ok is False
    assert "full" in detail
    assert "slim" in detail


def test_enforcer_does_not_use_slim_for_full_route(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = repo / ".hermes/state"
    (state / "precommit-mode.json").write_text(json.dumps({"mode": "slim"}))
    (state / "lane_event.json").write_text(json.dumps({"route": "full"}))
    result = subprocess.run(
        ["python3.11", str(ENFORCER), "--route", "full", "--state-dir", str(state),
         "--candidate-root", str(repo)],
        capture_output=True, text=True)
    assert "五关全过" not in result.stdout
    assert result.returncode != 0


def test_review_routes_declare_slim_forbidden() -> None:
    """机器事实：full/lean/hotfix/ai_release 不能使用 slim。"""
    contracts = json.loads((PACK / "workflow-shared-references/references/route-contracts.json").read_text())
    for route in ("full", "lean", "hotfix", "ai_release"):
        assert contracts["routes"][route]["slim_allowed"] is False
    for route in ("fast", "exploratory", "investigation", "audit"):
        assert contracts["routes"][route]["slim_allowed"] is True


def test_missing_tool_guard_fails_closed(tmp_path: Path) -> None:
    """缺 tool-guard.py 时给可读 FAIL（授权链路不成立），不是 FileNotFoundError。"""
    slim = load_slim()
    state = tmp_path / "state"
    state.mkdir()
    fake_root = tmp_path / "pack-copy"
    (fake_root / "scripts").mkdir(parents=True)
    ok, detail = slim.check_scope(tmp_path, state, fake_root, [])
    assert ok is False
    assert "tool-guard.py" in detail
