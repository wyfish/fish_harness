"""Deterministic evaluation gate: context suite + quick benchmarks vs baseline.

Usage: python3.11 scripts/eval_gate.py [--baseline scripts/eval_baseline.json]
Exit code 0 only when every configured threshold passes.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def run_gate(baseline_path: pathlib.Path) -> dict:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    context_eval = _load("fish_context_eval", ROOT / "scripts" / "context_eval.py")
    bench = _load("fish_bench", ROOT / "scripts" / "bench.py")

    ctx_cfg = baseline.get("context_long_horizon") or {}
    rounds = int(ctx_cfg.get("rounds", 4) or 4)
    context = context_eval.run_eval_suite(rounds=rounds)
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    enforced = context.get("enforced") or {}
    recall = context.get("recall") or {}
    check("context.enforced.passed", bool(enforced.get("passed")),
          json.dumps(enforced, ensure_ascii=False))
    check("context.enforced.retention",
          float(enforced.get("pinned_fact_retention", 0.0) or 0.0)
          >= float(ctx_cfg.get("min_enforced_retention", 0.99)),
          f"retention={enforced.get('pinned_fact_retention')}")
    if ctx_cfg.get("require_negative_control_detected", True):
        check("context.negative_control_detected",
              bool(context.get("negative_control_detected")),
              json.dumps(context.get("negative_control") or {}, ensure_ascii=False))
    check("context.recall.ledger_anchor",
          float(recall.get("ledger_anchor_recall", 0.0) or 0.0)
          >= float(ctx_cfg.get("min_recall_ledger_anchor", 0.9)),
          f"ledger_anchor_recall={recall.get('ledger_anchor_recall')}")
    check("context.recall.recovery",
          float(recall.get("recovery_recall", 0.0) or 0.0)
          >= float(ctx_cfg.get("min_recall_recovery", 0.9)),
          f"recovery_recall={recall.get('recovery_recall')}")

    bench_cfg = baseline.get("bench_quick") or {}
    bench_result = bench.run_all(turns=2, rounds=3)
    check("bench.passed", bool(bench_result.get("passed")),
          json.dumps(bench_result.get("compaction") or {}, ensure_ascii=False))
    if bench_cfg.get("require_zero_delta_events_persisted", True):
        growth = bench_result.get("jsonl_growth") or {}
        check("bench.streaming.delta_events_not_persisted",
              int(growth.get("delta_events_persisted", 1) or 0) == 0,
              json.dumps(growth, ensure_ascii=False))
    latency = bench_result.get("latency") or {}
    mean_ms = float(latency.get("mean_ms", 0.0) or 0.0)
    check("bench.latency.mean_ms", mean_ms <= float(bench_cfg.get("max_mean_latency_ms", 2000.0)),
          f"mean_ms={mean_ms}")
    compaction = bench_result.get("compaction") or {}
    if bench_cfg.get("require_compaction_passed", True):
        check("bench.compaction.passed", bool(compaction.get("passed")),
              json.dumps(compaction, ensure_ascii=False))
        recall_block = compaction.get("recall") or {}
        check("bench.compaction.recall_ledger",
              float(recall_block.get("ledger_anchor", 0.0) or 0.0)
              >= float(bench_cfg.get("min_recall_ledger_anchor", 0.99)),
              f"ledger_anchor={recall_block.get('ledger_anchor')}")
        horizon = compaction.get("horizon") or {}
        check("bench.compaction.pinned_retention",
              float(horizon.get("pinned_fact_retention", 0.0) or 0.0)
              >= float(bench_cfg.get("min_pinned_fact_retention", 0.99)),
              f"pinned_fact_retention={horizon.get('pinned_fact_retention')}")
    passed = all(item["ok"] for item in checks)
    external_result: dict = {}
    ext_cfg = baseline.get("external_bench") or {}
    if ext_cfg.get("require_baseline", True):
        external = _load("fish_external_bench", ROOT / "scripts" / "external_bench.py")
        external_result = external.gate_check(
            ROOT / str(ext_cfg.get("dataset", "scripts/bench_tasks/external_smoke.jsonl")),
            ROOT / str(ext_cfg.get("baseline", "scripts/external_baseline.json")),
            min_pass_rate=ext_cfg.get("min_pass_rate"))
        for item in external_result.get("checks", []):
            check(item["name"], bool(item["ok"]), item.get("detail", ""))
        passed = all(item["ok"] for item in checks)
    skill_summary: dict = {}
    try:
        import tempfile as _tempfile
        from fish_harness.skill_manager import ProjectSkillManager
        with _tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as _td:
            skill_report = ProjectSkillManager(ROOT, home=_td).verify(hashes=True)
        skill_summary = {"ok": bool(skill_report.get("ok")), "skills": skill_report.get("skills"),
                         "issues": (skill_report.get("issues") or [])[:10]}
        check("skills.project_verify", bool(skill_report.get("ok")),
              json.dumps(skill_summary, ensure_ascii=False)[:800])
        passed = all(item["ok"] for item in checks)
    except Exception as exc:  # noqa: BLE001 - gate failure is data
        check("skills.project_verify", False, f"{type(exc).__name__}: {exc}")
        passed = False
    return {"passed": passed, "baseline": str(baseline_path),
            "checks": checks, "context": context, "bench": bench_result,
            "external": external_result, "skills": skill_summary}


def main() -> int:
    parser = argparse.ArgumentParser(description="deterministic evaluation gate")
    parser.add_argument("--baseline", default=str(ROOT / "scripts" / "eval_baseline.json"))
    args = parser.parse_args()
    result = run_gate(pathlib.Path(args.baseline))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
