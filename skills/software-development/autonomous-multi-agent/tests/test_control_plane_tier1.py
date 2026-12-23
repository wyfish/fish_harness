#!/usr/bin/env python3
"""Tests for plan-md-to-json.py and dispatch-check.sh (tier-1 control-plane onboarding).

Run:  python3 -m pytest test_control_plane_tier1.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
PLAN_MD2JSON = SCRIPTS / "plan-md-to-json.py"
DISPATCH_CHECK = SCRIPTS / "dispatch-check.sh"

# ── Real-world-shaped sample: lianghua_chanlun kline-incremental-qfq plan.md ──
REAL_PLAN_MD = """\
# 增量同步前复权改造 — 任务计划

> 基于设计文档 `docs/review/2026-08-18_kline_incremental_qfq_design.md`（revision v6，五次评审 PASS）
> route: full · lane-id: kline-incremental-qfq · 2026-08-18

## 目标

增量同步 `_run_kline_update` 检测送转除权股 → K线同步完成后统一重刷 qfq + 全量缠论分析。

## 任务

### T1 — 新增 `qfq_resync.py`（除权股原子重刷）
- type: code
- objective: `resync_qfq_stocks(symbols, end_date) -> dict`，先拉取 qfq → validation → 零量过滤 → 事务内 DELETE+INSERT 原子替换
- files: `backend/app/services/data_sync/qfq_resync.py`（新增）
- checks: `python3.11 -m pytest tests/test_qfq_resync.py -q`
- tdd: required
- done: 函数实现 + 单测通过
- next: T2

### T2 — 新增 `detect_adj_stocks`（除权检测辅助）
- type: code
- objective: `detect_adj_stocks(trade_dates) -> set`，过滤送转
- files: `backend/app/services/data_sync/qfq_resync.py`
- checks: 单测
- tdd: required
- done: 函数实现 + 过滤单测通过
- next: T3

### T3 — 新增 `qfq_resync_queue` 表 + 队列 helper
- type: code + data
- objective: alembic migration 建表 + 入队 upsert
- files: `backend/alembic/versions/*_qfq_resync_queue.py`
- checks: migration 语法 + 队列状态流转单测
- tdd: required
- done: migration 可执行 + 队列逻辑正确
- next: T4

### T4 — 改 `admin.py::_run_kline_update`（公共步骤覆盖 4 出口）
- type: code
- objective: 提取 `_run_qfq_resync`，在 4 个出口调用
- files: `backend/app/api/admin.py`
- checks: 本地 import + 远程端到端验证（T7）
- tdd: waived
- done: 4 出口均调用
- next: T5

### T5 — 更新过时注释
- type: code
- objective: `kline_sync.py:273-274` 注释与实际行为一致
- files: `backend/app/services/data_sync/kline_sync.py`
- checks: 无
- tdd: not applicable
- done: 注释一致
- next: T6

### T6 — 单元测试
- type: code（测试）
- objective: T1/T2/T3 的本地纯单元测试
- files: `backend/tests/test_qfq_resync.py`、`backend/tests/test_detect_adj.py`
- checks: pytest -k "qfq or detect_adj"
- tdd: required
- done: 全部单测通过
- next: T7

### T7 — 远程验证
- type: verification
- objective: 部署后远程端到端验证
- files: 远程部署 + 验证脚本
- checks: 远程 DB 查询 + curl + 日志断言
- tdd: not applicable
- done: 远程验证全部通过
- next: 独立审查（delegate_task）

## 依赖与并行
- T1/T2/T3/T5 可并行（独立模块）
- T4 依赖 T1+T2+T3
- T6 依赖 T1+T2+T3
- T7 依赖 T4（部署后）

## Review 边界
- Batch A（数据同步层）：T1+T2+T3+T5+T6
- Batch B（主流程集成）：T4+T7
"""


def run_convert(md_text: str, *extra: str) -> subprocess.CompletedProcess:
    md = Path("/tmp/ctl_test_plan.md")
    md.write_text(md_text, encoding="utf-8")
    cmd = [sys.executable, str(PLAN_MD2JSON), str(md), "--stdout", *extra]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def test_converts_real_plan_7_tasks():
    r = run_convert(REAL_PLAN_MD)
    assert r.returncode == 0, r.stderr
    plan = json.loads(r.stdout)
    assert plan["route"] == "full"
    assert plan["lane_id"] == "kline-incremental-qfq"
    assert len(plan["tasks"]) == 7
    ids = [t["id"] for t in plan["tasks"]]
    assert ids == ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]


def test_dependencies_from_section():
    r = run_convert(REAL_PLAN_MD)
    plan = json.loads(r.stdout)
    by_id = {t["id"]: t for t in plan["tasks"]}
    # T4 depends on T1+T2+T3 (explicit section rule beats next-field chain)
    assert set(by_id["T4"]["depends_on"]) == {"T1", "T2", "T3"}
    assert set(by_id["T6"]["depends_on"]) == {"T1", "T2", "T3"}
    assert set(by_id["T7"]["depends_on"]) == {"T4"}
    assert by_id["T1"]["depends_on"] == []


def test_parallel_eligible_rules():
    r = run_convert(REAL_PLAN_MD)
    plan = json.loads(r.stdout)
    by_id = {t["id"]: t for t in plan["tasks"]}
    # T1 has no deps -> parallel; T4 depends on others -> sequential
    assert by_id["T1"]["parallel_eligible"] is True
    assert by_id["T5"]["parallel_eligible"] is True
    assert by_id["T4"]["parallel_eligible"] is False
    assert by_id["T7"]["parallel_eligible"] is False


def test_files_parsed():
    r = run_convert(REAL_PLAN_MD)
    plan = json.loads(r.stdout)
    t6 = [t for t in plan["tasks"] if t["id"] == "T6"][0]
    assert "backend/tests/test_qfq_resync.py" in t6["files"]
    assert "backend/tests/test_detect_adj.py" in t6["files"]


def test_tdd_and_acceptance():
    r = run_convert(REAL_PLAN_MD)
    plan = json.loads(r.stdout)
    t1 = [t for t in plan["tasks"] if t["id"] == "T1"][0]
    assert t1["tdd_status"] == "required"
    assert t1["done_definition"]
    assert t1["acceptance"]  # falls back to done line


def test_no_tasks_errors():
    r = run_convert("# 只有标题\n没有任务结构\n")
    assert r.returncode != 0
    assert "no task headings" in r.stderr


def test_missing_file_errors():
    r = subprocess.run(
        [sys.executable, str(PLAN_MD2JSON), "/tmp/does_not_exist_plan.md"],
        capture_output=True, text=True, timeout=15,
    )
    assert r.returncode == 1
    assert "not found" in r.stderr


def test_output_file_written(tmp_path):
    md = tmp_path / "p.md"
    md.write_text(REAL_PLAN_MD, encoding="utf-8")
    out = tmp_path / "plan.json"
    r = subprocess.run(
        [sys.executable, str(PLAN_MD2JSON), str(md), "-o", str(out)],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0
    plan = json.loads(out.read_text(encoding="utf-8"))
    assert len(plan["tasks"]) == 7


# ── dispatch-check.sh ──

def make_plan(tmp_path: Path, tasks: list[dict]) -> Path:
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"route": "lean", "tasks": tasks}, ensure_ascii=False), encoding="utf-8")
    return p


def test_dispatch_check_pass(tmp_path):
    # Use pytest's tmp_path instead of a fixed /tmp path: a shared hardcoded
    # directory made these tests pass only when an earlier run happened to leave
    # it behind (macOS periodically clears /tmp, which turned them red).
    p = make_plan(tmp_path, [{"id": "T1", "files": ["a.py"], "parallel_eligible": True}])
    r = subprocess.run(
        ["bash", str(DISPATCH_CHECK), str(p)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ALL PASS" in r.stdout


def test_dispatch_check_fail_on_overlap(tmp_path):
    p = make_plan(tmp_path, [
        {"id": "T1", "files": ["shared.py"], "parallel_eligible": True},
        {"id": "T2", "files": ["shared.py"], "parallel_eligible": True},
    ])
    r = subprocess.run(
        ["bash", str(DISPATCH_CHECK), str(p)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 1
    assert "FAILURES PRESENT" in r.stdout


def test_dispatch_check_missing_plan():
    r = subprocess.run(
        ["bash", str(DISPATCH_CHECK), "/tmp/nope_missing.json"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 2


def test_dispatch_check_log_entry(tmp_path):
    # --log with a cwd that has .hermes/state must record a daily log entry
    import tempfile, os
    d = tmp_path / "proj"
    (d / ".hermes" / "state" / "daily").mkdir(parents=True, exist_ok=True)
    p = make_plan(tmp_path, [{"id": "T1", "files": ["a.py"], "parallel_eligible": True}])
    r = subprocess.run(
        ["bash", str(DISPATCH_CHECK), str(p), "--log", "T1 PASS no issues"],
        capture_output=True, text=True, timeout=60, cwd=str(d),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    logs = list((d / ".hermes" / "state" / "daily").glob("*.jsonl"))
    assert logs, "daily log file missing"
    content = logs[0].read_text(encoding="utf-8")
    assert '"task_id": "T1"' in content
    assert '"verdict": "PASS"' in content
