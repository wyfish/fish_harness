#!/usr/bin/env python3.11
"""提交前 5 关（精简闸）：测试新鲜 / 构建过门 / 生产实测 / 授权范围 / 变更说明。

设计依据：2026-11-25 用户裁定把原先 12 项文书判定压到 5 条真正有价值的验证。
不再要求：三份审查 JSON、指纹冻结、final_green 重放、acceptance/quality 矩阵。

用法：
  python3.11 precommit-slim.py [--root <repo>] [--state-dir <dir>] [--json]
退出码 0 = 五关全过；1 = 有 FAIL（逐条打印原因）。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

TEST_ARTIFACTS = ("test-results.xml", "coverage.json", ".coverage")
PROD_MAX_AGE_HOURS = 24
FORBIDDEN_NAMES = (".env", ".env.local", ".git/hooks/pre-commit")
NOTES_NAMES = ("commit-notes.md", "spec-lite.md", "spec.md")


def _read_json(path: Path):
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _git(root: Path, *args: str) -> str | None:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return result.stdout


def _in_state(name: str, root: Path, state: Path) -> bool:
    try:
        (root / name).resolve().relative_to(state.resolve())
    except (ValueError, OSError):
        return False
    return True


def _changed_files(root: Path, state: Path) -> list[str] | None:
    """改动面；None 表示 git 无法给出（未知不等于干净，调用方必须 FAIL）。"""
    tracked = _git(root, "diff", "--name-only", "HEAD")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard")
    if tracked is None or untracked is None:
        return None
    names = {line.strip() for line in (tracked + untracked).splitlines() if line.strip()}
    # state 目录是证据不是候选源码：未 gitignore 时也不计入改动面
    return sorted(name for name in names if not _in_state(name, root, state))


def _route_limits(pack_root: Path, route: str) -> dict:
    contracts = _read_json(pack_root / "workflow-shared-references/references/route-contracts.json") or {}
    route_def = (contracts.get("routes") or {}).get(route) or {}
    if not isinstance(route_def, dict):
        return {}
    limits = {key: value for key, value in route_def.items() if key != "entry"}
    entry = route_def.get("entry")
    if isinstance(entry, dict):
        limits.update(entry)
    return limits


def _ref_path(state: Path, ref) -> Path | None:
    """output_ref 必须是 state 内的相对路径，且指向非空文件。"""
    if not isinstance(ref, str) or not ref.strip() or Path(ref).is_absolute():
        return None
    path = (state / ref).resolve()
    try:
        path.relative_to(state.resolve())
    except ValueError:
        return None
    return path if path.is_file() else None


def _load_guard(pack_root: Path):
    path = pack_root / "scripts/tool-guard.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("precommit_guard", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_tests(state: Path, cutoff: float) -> tuple[bool, str]:
    fresh = [name for name in TEST_ARTIFACTS
             if (state / name).is_file() and (state / name).stat().st_mtime > cutoff]
    if not fresh:
        return False, f"没有晚于本次会话的测试产物（需 {' / '.join(TEST_ARTIFACTS)} 之一）"
    record = _read_json(state / "tests.json")
    if record:
        if record.get("exit_code") != 0:
            return False, f"tests.json 记录 exit_code={record.get('exit_code')!r}"
        output_ref = record.get("output_ref")
        ref_path = _ref_path(state, output_ref)
        if ref_path is None:
            return False, "tests.json 的 output_ref 缺失、越界或文件不存在"
        if not ref_path.read_text(errors="replace").strip():
            return False, "tests.json 的输出文件为空"
        return True, f"{', '.join(fresh)} 新鲜；tests.json 记录 {record.get('commands') or record.get('command')} exit=0"
    return True, f"{', '.join(fresh)} 新鲜（未附 tests.json，仅凭时间戳）"


def check_build(root: Path, state: Path, changed: list[str]) -> tuple[bool, str]:
    record = _read_json(state / "build-evidence.json")
    if not record:
        return False, "缺少 build-evidence.json（记录构建/类型检查命令、exit_code、输出）"
    if record.get("exit_code") != 0:
        return False, f"build-evidence.json 记录 exit_code={record.get('exit_code')!r}"
    ref = record.get("output_ref")
    log_path = _ref_path(state, ref)
    if log_path is None:
        return False, "build-evidence.json 的 output_ref 缺失、越界或文件不存在"
    if not log_path.read_text(errors="replace").strip():
        return False, "build-evidence.json 的输出文件为空"
    dist = root / "frontend/dist/index.html"
    if any(name.startswith("frontend/src/") for name in changed):
        if not dist.is_file():
            return False, "前端源码有改动但 frontend/dist/index.html 不存在（未构建）"
        sources = [root / name for name in changed
                   if name.startswith("frontend/src/") and (root / name).is_file()]
        if sources and dist.stat().st_mtime < max(path.stat().st_mtime for path in sources):
            return False, "前端源码比 dist/index.html 新：需要重新构建"
    return True, f"构建记录 exit=0，输出非空（{ref}）"


def check_prod(state: Path) -> tuple[bool, str]:
    record = _read_json(state / "prod-verification.json")
    if not record:
        return False, "缺少 prod-verification.json（生产/真实数据实测记录）"
    try:
        checked = datetime.fromisoformat(str(record.get("checked_at")).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return False, "prod-verification.json 缺少可解析的 checked_at"
    if checked.tzinfo is None:
        return False, "prod-verification.json 的 checked_at 必须带时区偏移（如 +08:00 或 Z）"
    age = (datetime.now(timezone.utc) - checked).total_seconds() / 3600
    if age < 0:
        return False, f"prod-verification.json 的 checked_at 在未来（{-age:.1f} 小时后）"
    if age > PROD_MAX_AGE_HOURS:
        return False, f"prod-verification.json 已过期（{age:.1f} 小时前，上限 {PROD_MAX_AGE_HOURS}）"
    checks = record.get("checks")
    if not isinstance(checks, list) or not checks:
        return False, "prod-verification.json 的 checks 为空"
    weak = [item for item in checks if not isinstance(item, dict)
            or not str(item.get("name", "")).strip() or not str(item.get("evidence", "")).strip()]
    if weak:
        return False, "prod-verification.json 有缺 name/evidence 的条目"
    return True, f"{len(checks)} 条实测，{age:.1f} 小时前"


def _forbidden_touched(changed: list[str]) -> list[str]:
    return [name for name in changed
            if name in FORBIDDEN_NAMES or Path(name).name in FORBIDDEN_NAMES
            or name.startswith(".git/hooks/")]


def _event_route(state: Path) -> str:
    """Current lane route; missing/corrupt is not treated as a review route."""
    event = _read_json(state / "lane_event.json") or {}
    route = str(event.get("route") or "").strip()
    if route:
        return route
    plan = _read_json(state / "plan.json") or {}
    return str(plan.get("route") or "").strip()


def check_route_policy(state: Path, pack_root: Path | None = None) -> tuple[bool, str]:
    """slim 五关不能替代带 review 链的 route。

    full/lean/hotfix/ai_release 的 contract 要求 design/plan、独立评审、
    dual-review 或 final-verification；把它们压成五关会让“route=full”只剩
    一个标签。这里以 route-contracts.json 的 slim_allowed 为机器事实，
    fail-closed，必须改用 gate_enforcer 的完整 gate 链。
    """
    route = _event_route(state)
    pack_root = pack_root or Path(__file__).resolve().parents[1]
    route_def = (json.loads((pack_root / "workflow-shared-references/references/route-contracts.json").read_text()).get("routes") or {}).get(route) or {}
    allowed = route_def.get("slim_allowed")
    if allowed is False:
        return False, (
            f"route={route} 不允许使用 slim 五关；"
            "必须走 design/plan/TDD/review/final-verification 的完整 gate"
        )
    return True, f"route={route or '未标注'} 不要求完整 review gate"


def check_scope(root: Path, state: Path, pack_root: Path, changed: list[str]) -> tuple[bool, str]:
    guard = _load_guard(pack_root)
    if guard is None:
        return False, "无法加载 tool-guard.py，授权链路不成立"
    try:
        error = guard.validate_lane_event(state, root)
    except Exception as exc:  # 守卫自身异常不等于授权通过
        return False, f"tool-guard 校验异常：{type(exc).__name__}: {exc}"
    if error:
        detail = error.get("blocked_by") if isinstance(error, dict) else error
        return False, f"lane_event 无效：{detail}"
    event = _read_json(state / "lane_event.json") or {}
    route = str(event.get("route") or "").strip()
    if not route:
        return False, "lane_event 未标注 route，无法校验改动范围"
    limits = _route_limits(pack_root, route)
    limit = limits.get("max_files")
    if isinstance(limit, int) and len(changed) > limit:
        return False, f"改动 {len(changed)} 个文件，超过 {route} 路由上限 {limit}"
    touched = _forbidden_touched(changed)
    if touched:
        return False, f"改动触及禁止面：{', '.join(touched)}"
    return True, f"lane_event 有效（route={route or '未标注'}），改动 {len(changed)} 个文件"


def check_notes(state: Path) -> tuple[bool, str]:
    problems = []
    for name in NOTES_NAMES:
        path = state / name
        if not path.is_file():
            continue
        body = path.read_text(errors="replace")
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        if len(lines) < 3:
            problems.append(f"{name} 内容过短（{len(lines)} 行）")
            continue
        if "回滚" not in body:
            problems.append(f"{name} 缺少回滚说明")
            continue
        return True, f"{name} 已记录（{len(lines)} 行，含回滚）"
    if problems:
        return False, "；".join(problems)
    return False, f"缺少变更说明（{' / '.join(NOTES_NAMES)} 之一，需含回滚）"


def run(root: Path, state: Path, pack_root: Path) -> dict:
    changed = _changed_files(root, state)
    if changed is None:
        return {"valid": False, "checks": [{
            "check": "改动面",
            "status": "FAIL",
            "detail": "git 无法给出改动列表（非仓库 / 无提交 / dubious ownership），拒绝判定",
        }]}
    # 测试新鲜度对标「被改动的源码」而不是 token 时间：重签 token 不该要求重跑测试。
    stamps = [(root / name).stat().st_mtime for name in changed if (root / name).is_file()]
    cutoff = max(stamps) if stamps else 0.0
    checks = [
        ("测试新鲜", *check_tests(state, cutoff)),
        ("构建过门", *check_build(root, state, changed)),
        ("生产实测", *check_prod(state)),
        ("授权范围", *check_scope(root, state, pack_root, changed)),
        ("路线门", *check_route_policy(state, pack_root)),
        ("变更说明", *check_notes(state)),
    ]
    rows = [{"check": name, "status": "PASS" if good else "FAIL", "detail": detail}
            for name, good, detail in checks]
    return {"valid": all(row["status"] == "PASS" for row in rows), "checks": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description="提交前 5 关（精简闸）")
    parser.add_argument("--root", default=None)
    parser.add_argument("--state-dir", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    pack_root = Path(__file__).resolve().parents[1]
    root = Path(args.root).resolve() if args.root else Path(
        _git(Path.cwd(), "rev-parse", "--show-toplevel") or os.getcwd()).resolve()
    state = Path(args.state_dir).resolve() if args.state_dir else root / ".hermes/state"
    result = run(root, state, pack_root)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        for row in result["checks"]:
            print(f"[{row['status']}] {row['check']}：{row['detail']}")
        print("pre-commit: 五关全过" if result["valid"] else "pre-commit: 未通过")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
