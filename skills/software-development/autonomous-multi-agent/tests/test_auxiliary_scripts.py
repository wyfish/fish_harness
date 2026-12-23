"""Regression tests for retained multi-agent control-plane scripts.

Covers pure-function tests for the A-class scripts retained after the
2026-08-20 triage: context_compactor and review_batcher.

Scripts triaged out (deleted: goal_evaluator/setup_watchdog/durable_coordinator/
migrate_to_store/state_store; archived: dynamic_orchestrator/coordinator_heartbeat/
graceful_degradation/intelligent_recovery/runtime_conflict_detector/handoff_validator)
are no longer covered here.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]


def _load(relpath: str):
    script = PACK / relpath
    spec = importlib.util.spec_from_file_location(script.stem, script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[script.stem] = mod
    spec.loader.exec_module(mod)
    return mod


context_compactor = _load("autonomous-multi-agent/scripts/context_compactor.py")
review_batcher = _load("autonomous-multi-agent/scripts/review_batcher.py")


# ═══════════════════════════════════════════════════════════════════════════
# context_compactor
# ═══════════════════════════════════════════════════════════════════════════

class TestContextCompactor:
    def test_chars_to_tokens(self):
        assert context_compactor._chars_to_tokens(0) == 1  # floor at 1
        assert context_compactor._chars_to_tokens(350) == 100  # 350/3.5

    def test_estimate_context_tokens(self):
        n = context_compactor.estimate_context_tokens("a" * 350, "", "")
        assert n == 100

    def test_should_compact_explicit_threshold(self):
        assert context_compactor.should_compact(101, threshold=100) is True
        assert context_compactor.should_compact(100, threshold=100) is False

    def test_should_compact_model_window(self):
        # default threshold_fraction 0.80 of model window; "default" window used
        # below 80% -> no; above -> yes
        assert context_compactor.should_compact(1, model="default") is False
        # explicit threshold overrides
        assert context_compactor.should_compact(101, threshold=100) is True
        assert context_compactor.should_compact(99, threshold=100) is False

    def test_compact_context_legacy_api_without_archive_is_lossless(self):
        history = [{"role": "user", "content": f"msg{i}"} for i in range(20)]
        original = json.loads(json.dumps(history))
        compacted = context_compactor.compact_context(history, keep_last_n=5)
        assert compacted == original
        assert history == original
        assert not any(message.get("compacted") for message in compacted)

    def test_compact_context_keeps_last_n_after_verified_archive(self, tmp_path):
        history = [{"role": "user", "content": f"msg{i}", "tool_metadata": {"i": i}}
                   for i in range(20)]
        archive = tmp_path / "history.json"
        compacted = context_compactor.compact_context(
            history, keep_last_n=5, archive_path=archive)
        assert len(compacted) == 6
        assert compacted[1:] == history[-5:]
        assert compacted[0].get("compacted") is True
        assert archive.is_file()
        assert context_compactor.restore_context(compacted) == history

    def test_compact_context_noop_when_small(self):
        history = [{"role": "user", "content": "hi"}]
        compacted = context_compactor.compact_context(history, keep_last_n=10)
        assert compacted == history


# ═══════════════════════════════════════════════════════════════════════════
# review_batcher
# ═══════════════════════════════════════════════════════════════════════════

def _task(tid: str, files: list[str], parallel: bool = True, deps: list[str] | None = None):
    return {"id": tid, "files": files, "parallel_eligible": parallel,
            "depends_on": deps or [], "status": "complete"}


class TestReviewBatcher:
    def test_are_batch_eligible_clean(self):
        tasks = [_task("T1", ["a.py"]), _task("T2", ["b.py"])]
        eligible, _ = review_batcher.are_batch_eligible(tasks)
        assert eligible is True

    def test_are_batch_eligible_single(self):
        eligible, _ = review_batcher.are_batch_eligible([_task("T1", ["a.py"])])
        assert eligible is False

    def test_are_batch_eligible_overlap(self):
        tasks = [_task("T1", ["a.py"]), _task("T2", ["a.py"])]
        eligible, _ = review_batcher.are_batch_eligible(tasks)
        assert eligible is False

    def test_are_batch_eligible_inter_dependency(self):
        tasks = [_task("T1", ["a.py"]), _task("T2", ["b.py"], deps=["T1"])]
        eligible, _ = review_batcher.are_batch_eligible(tasks)
        assert eligible is False

    def test_estimate_savings_empty(self):
        result = review_batcher.estimate_savings([])
        # dict with savings info; zero tasks -> no savings
        assert isinstance(result, dict)
        assert result.get("total_tasks", 0) == 0

    def test_estimate_savings_positive(self):
        result = review_batcher.estimate_savings(
            [_task("T1", ["a.py"]), _task("T2", ["b.py"]), _task("T3", ["c.py"])],
        )
        assert isinstance(result, dict)
        assert result.get("total_tasks", 0) == 3
        savings = result.get("estimated_savings") or result.get("savings") or 0
        assert savings >= 0

    def test_extract_files(self):
        files = review_batcher.extract_files(_task("T1", ["a.py", "b.py"]))
        assert files == {"a.py", "b.py"}


# Daily-log unit separation: real CLI auto/record/load/summary feedback.
daily_log = _load("autonomous-multi-agent/scripts/daily_log.py")


def _daily_cli(tmp_path, *args):
    proc = subprocess.run(
        [sys.executable, "-B", str(PACK / "autonomous-multi-agent/scripts/daily_log.py"),
         *args, "--log-dir", str(tmp_path / "daily")],
        cwd=tmp_path, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


class TestDailyLogUnits:
    def test_auto_token100_is_usage_not_money(self, tmp_path):
        task = tmp_path / "task.json"
        task.write_text(json.dumps({"task_id": "T100", "status": "complete",
                                    "token_usage": {"total": 100}}))
        entry = _daily_cli(tmp_path, "auto", "--task-json", str(task))
        assert entry["usage_tokens"] == 100
        assert entry.get("cost") is None
        loaded = _daily_cli(tmp_path, "load")
        assert loaded == [entry]
        summary = _daily_cli(tmp_path, "summary")
        assert summary["usage_tokens"] == 100
        assert summary["total_cost"] is None
        assert summary["cost_totals"] == []

    def test_explicit_currency_cost_and_usage_roundtrip(self, tmp_path):
        entry = _daily_cli(tmp_path, "record", "--task-id", "paid", "--cost", "1.25",
                           "--cost-unit", "currency", "--cost-currency", "USD",
                           "--cost-basis", "provider invoice", "--usage-tokens", "100")
        assert entry["cost"] == 1.25
        assert entry["cost_status"] == "REPORTED"
        assert entry["usage_tokens"] == 100
        assert entry["cost_currency"] == "USD"
        assert _daily_cli(tmp_path, "load") == [entry]
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] == 1.25
        assert summary["cost_currency"] == "USD"
        assert summary["cost_basis"] == "provider invoice"
        assert summary["cost_totals"] == [{"currency": "USD", "unit": "currency",
                                             "basis": "provider invoice", "amount": 1.25}]

    def test_legacy_cost_cli_is_unverified_not_billing(self, tmp_path):
        entry = _daily_cli(tmp_path, "record", "--task-id", "legacy", "--cost", "100")
        assert entry["cost"] == 100  # preserve the caller's scalar, never reinterpret it
        assert entry["cost_status"] == "UNVERIFIED"
        assert "usage_tokens" not in entry
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] is None
        assert summary["unverified_cost_entries"] == 1
        assert summary["cost_totals"] == []

    def test_auto_explicit_cost_is_separate_from_tokens(self, tmp_path):
        task = tmp_path / "task.json"
        task.write_text(json.dumps({"task_id": "paid-auto", "status": "complete",
                                    "token_usage": {"total": 100}, "cost": 0.5,
                                    "cost_unit": "currency", "cost_currency": "EUR",
                                    "cost_basis": "provider invoice"}))
        entry = _daily_cli(tmp_path, "auto", "--task-json", str(task))
        assert entry["usage_tokens"] == 100
        assert entry["cost"] == 0.5
        assert entry["cost_status"] == "REPORTED"

    def test_summary_never_sums_mixed_currency_or_basis(self, tmp_path):
        for tid, currency, basis in (("usd", "USD", "invoice"), ("eur", "EUR", "invoice"),
                                      ("estimate", "USD", "estimate")):
            _daily_cli(tmp_path, "record", "--task-id", tid, "--cost", "1",
                       "--cost-unit", "currency", "--cost-currency", currency, "--cost-basis", basis)
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] is None
        assert len(summary["cost_totals"]) == 3

    def test_old_log_is_not_converted_or_counted_as_money(self, tmp_path):
        directory = tmp_path / "daily"
        directory.mkdir()
        legacy = {"task_id": "old", "cost": 100, "route": "lean", "verdict": "PASS"}
        path = directory / (daily_log.date.today().isoformat() + ".jsonl")
        original = json.dumps(legacy) + "\n"
        path.write_text(original)
        assert _daily_cli(tmp_path, "load") == [legacy]
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] is None
        assert summary["usage_tokens"] is None
        assert summary["cost_totals"] == []
        assert path.read_text() == original

    def test_unknown_cost_does_not_become_zero_or_partial_total(self, tmp_path):
        _daily_cli(tmp_path, "record", "--task-id", "paid", "--cost", "0",
                   "--cost-unit", "currency", "--cost-currency", "USD", "--cost-basis", "invoice")
        _daily_cli(tmp_path, "record", "--task-id", "unknown")
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] is None
        assert summary["unknown_cost_entries"] == 1
        assert summary["cost_totals"][0]["amount"] == 0

    def test_unknown_and_partial_metadata_never_become_verified_money(self, tmp_path):
        for task_id, metadata in (("unknown", ("--cost-currency", "UNKNOWN")),
                                  ("partial", ("--cost-currency", "USD", "--cost-basis", "invoice")),
                                  ("tokens", ("--cost-unit", "currency", "--cost-currency", "USD", "--cost-basis", "token_usage.total"))):
            entry = _daily_cli(tmp_path, "record", "--task-id", task_id, "--cost", "100", *metadata)
            assert entry["cost_status"] == "UNVERIFIED"
        summary = _daily_cli(tmp_path, "summary")
        assert summary["cost_totals"] == []
        assert summary["total_cost"] is None
        assert summary["unverified_cost_entries"] == 3

    def test_explicit_legacy_metadata_remains_summarizable_without_rewriting(self, tmp_path):
        directory = tmp_path / "daily"
        directory.mkdir()
        entry = {"task_id": "legacy-monetary", "cost": 2, "cost_unit": "currency",
                 "cost_currency": "USD", "cost_basis": "invoice"}
        path = directory / (daily_log.date.today().isoformat() + ".jsonl")
        original = json.dumps(entry) + "\n"
        path.write_text(original)
        summary = _daily_cli(tmp_path, "summary")
        assert summary["total_cost"] == 2
        assert path.read_text() == original

    def test_unknown_token_usage_auto_keeps_cost_unknown(self, tmp_path):
        task = tmp_path / "task.json"
        task.write_text(json.dumps({"task_id": "unknown-usage", "status": "complete", "token_usage": None}))
        entry = _daily_cli(tmp_path, "auto", "--task-json", str(task))
        assert entry.get("usage_tokens") is None
        assert entry.get("cost") is None
        assert _daily_cli(tmp_path, "summary")["total_cost"] is None

    def test_unit_mixing_and_invalid_numbers_rejected(self, tmp_path):
        script = str(PACK / "autonomous-multi-agent/scripts/daily_log.py")
        cases = [("--cost", "100", "--cost-unit", "tokens", "--cost-currency", "USD", "--cost-basis", "invoice"),
                 ("--cost", "nan"), ("--cost", "inf"), ("--cost", "-1"),
                 ("--usage-tokens", "-1"), ("--usage-tokens", "1.5")]
        for args in cases:
            proc = subprocess.run([sys.executable, "-B", script, "record", "--task-id", "invalid",
                                   *args, "--log-dir", str(tmp_path / "invalid-daily")],
                                  cwd=tmp_path, text=True, capture_output=True)
            assert proc.returncode != 0, args
        assert not (tmp_path / "invalid-daily").exists()

