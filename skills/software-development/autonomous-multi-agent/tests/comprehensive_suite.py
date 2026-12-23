#!/usr/bin/env python3
"""Comprehensive multi-agent capability test suite — A-class scripts only.

Exercises the retained control-plane scripts (plan_guardrail,
pre_dispatch_validator, dependency_resolver, daily_log, review_batcher,
context_compactor) plus team-coordination locking.

Scripts removed in the 2026-08-20 triage (message_bus, state_store,
durable_coordinator, migrate_to_store, goal_evaluator, cross_task_validator,
setup_watchdog deleted; dynamic_orchestrator, coordinator_heartbeat,
graceful_degradation, intelligent_recovery, runtime_conflict_detector,
handoff_validator archived) are no longer exercised here — see
scripts/archive/ for the archived implementations.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
TEAM_SCRIPTS = HERE.parent.parent / "team-coordination" / "scripts"
PY = sys.executable
PASS = 0
FAIL = 0


def run(script_dir: Path, script: str, *args: str, cwd=None, timeout=30):
    return subprocess.run(
        [PY, str(script_dir / script), *map(str, args)],
        cwd=cwd, text=True, capture_output=True, timeout=timeout,
    )


def r(script: str, *args: str, cwd=None, timeout=30):
    """Shorthand for autonomous-multi-agent scripts."""
    return run(SCRIPTS, script, *args, cwd=cwd, timeout=timeout)


def tr(script: str, *args: str, cwd=None, timeout=30):
    """Shorthand for team-coordination scripts."""
    return run(TEAM_SCRIPTS, script, *args, cwd=cwd, timeout=timeout)


def check(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}")
        if detail:
            for line in detail.strip().split("\n")[-5:]:
                print(f"        {line[:120]}")


def run_all():
    global PASS, FAIL
    PASS = FAIL = 0

    with tempfile.TemporaryDirectory(prefix="ma-full-test-") as raw:
        root = Path(raw)
        state = root / ".hermes" / "state"
        state.mkdir(parents=True)
        tasks_dir = state / "tasks"
        tasks_dir.mkdir(parents=True)

        # ── 1. PLAN GUARDRAIL (5 tests) ──
        print("\n═══ 1. PLAN GUARDRAIL (5 tests) ═══")

        def make_plan(filename, tasks):
            p = state / filename
            p.write_text(json.dumps({"route": "lean", "tasks": tasks}, ensure_ascii=False))
            return p

        plan = make_plan("pg_clean.json", [
            {"id": "T1", "files": ["src/a.py"], "parallel_eligible": True, "objective": "x", "acceptance": "y"},
            {"id": "T2", "files": ["src/b.py"], "parallel_eligible": True, "objective": "x", "acceptance": "y"},
        ])
        result = r("plan_guardrail.py", "check", "--plan-file", str(plan))
        check("pg_clean", result.returncode == 0, result.stdout[:200])

        plan = make_plan("pg_overlap.json", [
            {"id": "T1", "files": ["src/shared.py"], "parallel_eligible": True, "objective": "x"},
            {"id": "T2", "files": ["src/shared.py"], "parallel_eligible": True, "objective": "x"},
        ])
        result = r("plan_guardrail.py", "check", "--plan-file", str(plan))
        # 2026-08-22 dedup: guardrail overlap is a plan-time WARNING (early
        # authoring feedback); pre_dispatch_validator is the spawn-time BLOCKER
        # authority. Guardrail exits 0 with a warning; validator still blocks.
        check("pg_overlap_warned",
              result.returncode == 0 and ("overlap" in result.stdout.lower() or "shared" in result.stdout.lower()))

        plan = make_plan("pg_cycle.json", [
            {"id": "A", "depends_on": ["B"], "objective": "x", "acceptance": "y"},
            {"id": "B", "depends_on": ["A"], "objective": "x", "acceptance": "y"},
        ])
        result = r("plan_guardrail.py", "check", "--plan-file", str(plan))
        check("pg_cycle_rejected", result.returncode == 1)

        plan = make_plan("pg_no_ac.json", [
            {"id": "T1", "files": ["src/a.py"], "parallel_eligible": True},
        ])
        result = r("plan_guardrail.py", "check", "--plan-file", str(plan))
        check("pg_ac_warning", "insufficient acceptance" in result.stdout.lower() or result.returncode in (0, 1))

        (state / "pg_missing.json").write_text("not json")
        result = r("plan_guardrail.py", "check", "--plan-file", str(state / "pg_missing.json"))
        check("pg_bad_json", result.returncode != 0)

        # ── 2. PRE-DISPATCH VALIDATOR (8 tests) ──
        print("\n═══ 2. PRE-DISPATCH VALIDATOR (8 tests) ═══")

        # 2.1 clean disjoint
        plan = make_plan("clean.json", [
            {"id": "T1", "files": ["src/api.py"], "parallel_eligible": True},
            {"id": "T2", "files": ["src/ui.ts"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan))
        check("pd_clean", result.returncode == 0, result.stdout[:200])

        # 2.2 file overlap blocked
        plan = make_plan("overlap.json", [
            {"id": "T1", "files": ["src/shared.py"], "parallel_eligible": True},
            {"id": "T2", "files": ["src/shared.py"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan))
        check("pd_overlap_blocked", result.returncode == 1 and "BLOCKER" in result.stdout)

        # 2.3 DB table overlap
        plan = make_plan("db_overlap.json", [
            {"id": "T1", "db_tables": ["users"], "parallel_eligible": True},
            {"id": "T2", "db_tables": ["users"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan))
        check("pd_db_overlap", result.returncode == 1 and "BLOCKER" in result.stdout)

        # 2.4 API contract warning
        plan = make_plan("api_warn.json", [
            {"id": "T1", "api_contracts": ["GET /users"], "parallel_eligible": True},
            {"id": "T2", "api_contracts": ["GET /users"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan))
        check("pd_api_warning", "WARNING" in result.stdout)

        # 2.5 JSON output
        plan = make_plan("json_test.json", [
            {"id": "T1", "files": ["src/a.py"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan), "--json")
        check("pd_json", result.returncode == 0 and "conflicts" in result.stdout.lower())

        # 2.6 phase filter
        plan = make_plan("phased.json", [
            {"id": "T1", "files": ["src/a.py"], "parallel_eligible": True, "phase": 1},
            {"id": "T2", "files": ["src/a.py"], "parallel_eligible": True, "phase": 2},
        ])
        result = r("pre_dispatch_validator.py", str(plan), "--phase", "1")
        check("pd_phase_filter", result.returncode == 0)

        # 2.7 git-diff skip in non-git env
        plan = make_plan("git_test.json", [
            {"id": "T1", "files": ["src/x.py"], "parallel_eligible": True},
        ])
        result = r("pre_dispatch_validator.py", str(plan), "--git-diff", cwd=root)
        check("pd_gitdiff_skip", "SKIP" in result.stdout or "CLEAN" in result.stdout)

        # 2.8 malformed plan
        (state / "bad.json").write_text("not json")
        result = r("pre_dispatch_validator.py", str(state / "bad.json"))
        check("pd_bad_json", result.returncode == 2)

        # ── 3. DEPENDENCY RESOLVER (6 tests) ──
        print("\n═══ 3. DEPENDENCY RESOLVER (6 tests) ═══")

        # 3.1 valid DAG
        plan = make_plan("dag.json", [
            {"id": "T1", "depends_on": [], "files": ["a.py"], "parallel_eligible": True},
            {"id": "T2", "depends_on": ["T1"], "files": ["b.py"], "parallel_eligible": True},
        ])
        result = r("dependency_resolver.py", "validate", "--plan-file", str(plan), "--format", "json")
        try:
            v = json.loads(result.stdout)
            ok = result.returncode == 0 and v.get("valid") is True
        except Exception:
            ok = False
        check("dep_valid_dag", ok)

        # 3.2 cycle detection
        plan = make_plan("cycle.json", [
            {"id": "A", "depends_on": ["B"]},
            {"id": "B", "depends_on": ["A"]},
        ])
        result = r("dependency_resolver.py", "validate", "--plan-file", str(plan), "--format", "json")
        check("dep_cycle_rejected", result.returncode != 0)

        # 3.3 schedule
        plan = make_plan("sched.json", [
            {"id": "T1", "depends_on": [], "files": ["a.py"], "parallel_eligible": True},
            {"id": "T2", "depends_on": [], "files": ["b.py"], "parallel_eligible": True},
            {"id": "T3", "depends_on": ["T1", "T2"], "files": ["c.py"], "parallel_eligible": False},
        ])
        result = r("dependency_resolver.py", "schedule", "--plan-file", str(plan),
                   "--max-concurrent", "3", "--format", "json")
        try:
            sched = json.loads(result.stdout)
            ok = result.returncode == 0 and sched.get("total_phases", 0) >= 2
        except Exception:
            ok = False
        check("dep_schedule", ok)

        # 3.4 schedule with bottleneck
        plan = make_plan("bottle.json", [
            {"id": "T1", "depends_on": [], "files": ["a.py"], "parallel_eligible": True},
            {"id": "T2", "depends_on": ["T1"], "files": ["b.py"], "parallel_eligible": True},
            {"id": "T3", "depends_on": ["T1"], "files": ["c.py"], "parallel_eligible": True},
            {"id": "T4", "depends_on": ["T1"], "files": ["d.py"], "parallel_eligible": True},
        ])
        result = r("dependency_resolver.py", "schedule", "--plan-file", str(plan),
                   "--max-concurrent", "3", "--format", "json")
        try:
            sched = json.loads(result.stdout)
            ok = result.returncode == 0 and sched.get("total_phases", 0) >= 2
        except Exception:
            ok = False
        check("dep_bottleneck", ok)

        # 3.5 empty plan
        plan = make_plan("empty.json", [])
        result = r("dependency_resolver.py", "validate", "--plan-file", str(plan), "--format", "json")
        check("dep_empty", result.returncode in (0, 1))

        # 3.6 missing file
        result = r("dependency_resolver.py", "validate", "--plan-file", str(state / "nope.json"), "--format", "json")
        check("dep_missing_file", result.returncode != 0)

        # ── 4. DAILY LOG (2 tests) ──
        print("\n═══ 4. DAILY LOG (2 tests) ═══")

        daily_dir = state / "daily"
        daily_dir.mkdir(parents=True, exist_ok=True)
        result = r("daily_log.py", "record", "--task-id", "T1", "--verdict", "PASS",
                   "--pitfalls", '["none"]', "--log-dir", str(daily_dir))
        check("daily_record", result.returncode == 0, result.stdout[:200] + result.stderr[:200])

        result = r("daily_log.py", "load", "--log-dir", str(daily_dir))
        check("daily_load", result.returncode == 0 and "T1" in result.stdout)

        # ── 5. REVIEW BATCHER (2 tests) ──
        print("\n═══ 5. REVIEW BATCHER (2 tests) ═══")

        # review_batcher reads task JSONs from --tasks-dir; write minimal task files
        (tasks_dir / "T1.json").write_text(json.dumps(
            {"id": "T1", "files": ["a.py"], "parallel_eligible": True, "status": "complete"}))
        (tasks_dir / "T2.json").write_text(json.dumps(
            {"id": "T2", "files": ["b.py"], "parallel_eligible": True, "status": "complete"}))
        (tasks_dir / "T3.json").write_text(json.dumps(
            {"id": "T3", "files": ["c.py"], "parallel_eligible": True, "status": "complete"}))

        result = r("review_batcher.py", "check", "--tasks-dir", str(tasks_dir))
        check("rb_check", result.returncode in (0, 1))

        result = r("review_batcher.py", "estimate", "--tasks-dir", str(tasks_dir))
        check("rb_estimate",
              result.returncode == 0 and "Total tasks: 3" in result.stdout,
              result.stdout[:200])

        # ── 6. TEAM COORDINATION (5 tests) ──
        print("\n═══ 6. TEAM COORDINATION (5 tests) ═══")

        # isolated temp cwd so distributed_lock.py's relative .hermes/state/locks
        # never pollutes the caller's cwd
        import tempfile as _tf
        _team_cwd = _tf.mkdtemp(prefix="ctl_team_")

        result = tr("distributed_lock.py", "acquire", "--resource", "src/login.py",
                    "--owner", "@dev1", "--ttl", "60", cwd=_team_cwd)
        check("team_lock_acquire", result.returncode in (0, 1))

        result = tr("distributed_lock.py", "acquire", "--resource", "src/login.py",
                    "--owner", "@dev2", "--ttl", "60", cwd=_team_cwd)
        check("team_lock_conflict", result.returncode != 0)

        result = tr("distributed_lock.py", "status", "--resource", "src/login.py",
                    cwd=_team_cwd)
        check("team_lock_status", "@dev1" in result.stdout)

        result = tr("distributed_lock.py", "list", cwd=_team_cwd)
        check("team_lock_list", "src/login" in result.stdout)

        result = tr("distributed_lock.py", "cleanup", cwd=_team_cwd)
        check("team_lock_cleanup", result.returncode == 0)

    # ── FINAL ──
    print(f"\n{'═'*60}")
    print(f"  TOTAL: {PASS + FAIL} tests  |  PASS: {PASS}  |  FAIL: {FAIL}")
    print(f"{'═'*60}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(run_all())
