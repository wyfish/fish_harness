#!/usr/bin/env python3
"""Repeatable validation harness for the multi-agent control-plane scripts (A-class).

Validates deterministic control-plane behavior of the retained scripts:
dependency_resolver, pre_dispatch_validator, plan_guardrail, daily_log,
review_batcher, context_compactor. It does not spawn Hermes agents and must
not be cited as proof of autonomous runtime execution.

Scripts triaged out in 2026-08-20 (deleted: message_bus/state_store/
durable_coordinator/migrate_to_store/goal_evaluator/cross_task_validator/
setup_watchdog; archived: dynamic_orchestrator/coordinator_heartbeat/
graceful_degradation/intelligent_recovery/runtime_conflict_detector/
handoff_validator) are no longer validated here.
"""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone, timedelta
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"


def run(script: str, *args, cwd: Path | None = None):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *map(str, args)],
        cwd=cwd, text=True, capture_output=True, timeout=30,
    )


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def checks() -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    with tempfile.TemporaryDirectory(prefix="multi-agent-validation-") as raw:
        root = Path(raw)
        state = root / ".hermes" / "state"
        state.mkdir(parents=True)
        plan = state / "plan.json"
        base = {"route": "lean", "tasks": [
            {"id": "T1", "objective": "backend", "parallel_eligible": True, "depends_on": [], "files": ["src/api.py"], "acceptance": "api works"},
            {"id": "T2", "objective": "frontend", "parallel_eligible": True, "depends_on": [], "files": ["src/ui.ts"], "acceptance": "ui works"},
            {"id": "T3", "objective": "integration", "parallel_eligible": False, "depends_on": ["T1", "T2"], "files": ["tests/e2e.py"], "acceptance": "e2e green"},
        ]}
        write(plan, base)

        # dependency_resolver
        r = run("dependency_resolver.py", "validate", "--plan-file", plan, "--format", "json")
        out.append(("dag_valid", r.returncode == 0, r.stdout + r.stderr))
        r = run("dependency_resolver.py", "schedule", "--plan-file", plan, "--max-concurrent", "3", "--format", "json")
        try:
            schedule = json.loads(r.stdout)
            ok = r.returncode == 0 and schedule.get("total_phases", 0) >= 2
        except Exception:
            ok = False
        out.append(("dag_schedule", ok, r.stdout + r.stderr))
        # cycle rejection
        cyc = state / "cycle.json"
        write(cyc, {"route": "lean", "tasks": [
            {"id": "A", "depends_on": ["B"]},
            {"id": "B", "depends_on": ["A"]},
        ]})
        r = run("dependency_resolver.py", "validate", "--plan-file", cyc, "--format", "json")
        out.append(("cycle_rejected", r.returncode != 0, r.stdout + r.stderr))

        # pre_dispatch_validator
        r = run("pre_dispatch_validator.py", plan)
        out.append(("disjoint_preflight", r.returncode == 0, r.stdout + r.stderr))
        overlap = state / "overlap.json"
        write(overlap, {"route": "lean", "tasks": [
            {"id": "T1", "files": ["src/shared.py"], "parallel_eligible": True},
            {"id": "T2", "files": ["src/shared.py"], "parallel_eligible": True},
        ]})
        r = run("pre_dispatch_validator.py", overlap)
        out.append(("overlap_blocked", r.returncode == 1 and "BLOCKER" in r.stdout, r.stdout + r.stderr))

        # plan_guardrail
        r = run("plan_guardrail.py", "check", "--plan-file", plan, "--json")
        try:
            verdict = json.loads(r.stdout).get("verdict", "")
            ok = verdict == "PASS" or "BLOCKED" in verdict
        except Exception:
            ok = False
        out.append(("guardrail_clean", ok, r.stdout + r.stderr))
        bad = state / "bad.json"
        write(bad, {"route": "lean", "tasks": [
            {"id": "T1", "files": ["a.py"], "parallel_eligible": True},
            {"id": "T2", "files": ["a.py"], "parallel_eligible": True},
        ]})
        r = run("plan_guardrail.py", "check", "--plan-file", bad, "--json")
        try:
            data = json.loads(r.stdout)
            # 2026-08-22 dedup: guardrail overlap is now WARNING (plan-time
            # feedback); pre_dispatch_validator remains the spawn-time BLOCKER.
            verdict = data.get("verdict", "")
            overlap_warn = any(i.get("category") == "overlap" for i in data.get("issues", []))
            ok = verdict == "PASS" and overlap_warn and data.get("warnings", 0) >= 1
        except Exception:
            ok = False
        out.append(("guardrail_overlap_warned", ok, r.stdout + r.stderr))

        # daily_log
        daily = state / "daily"
        daily.mkdir(parents=True, exist_ok=True)
        r = run("daily_log.py", "record", "--task-id", "T1", "--verdict", "PASS",
                "--pitfalls", '["none"]', "--log-dir", daily)
        out.append(("daily_record", r.returncode == 0, r.stdout + r.stderr))
        r = run("daily_log.py", "load", "--log-dir", daily)
        out.append(("daily_load", r.returncode == 0 and "T1" in r.stdout, r.stdout + r.stderr))

        # review_batcher
        tasks_dir = state / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        for tid in ("T1", "T2"):
            write(tasks_dir / f"{tid}.json", {"id": tid, "files": [f"{tid}.py"], "parallel_eligible": True, "status": "complete"})
        r = run("review_batcher.py", "estimate", "--tasks-dir", tasks_dir)
        out.append(("review_batch_estimate", r.returncode == 0 and "Total tasks: 2" in r.stdout, r.stdout + r.stderr))

        # context_compactor
        r = run("context_compactor.py", "estimate", "--help")
        out.append(("context_compactor_help", r.returncode == 0, r.stdout + r.stderr))

    return out


def validate_live_bundle(state_dir: Path, evidence_dir: Path, candidate_root: Path, *, now=None) -> dict:
    """Read one explicit durable bundle; hashes do not authenticate live identities.

    Never scans history, selects by mtime, executes supplied commands or spawns.
    """
    sys.path.insert(0, str(HERE.parents[1] / 'workflow-shared-references/scripts'))
    from gate_enforcer import compute_candidate_fingerprint
    from route_contracts import dependency_context_valid, FINGERPRINT_VERSION
    state, bundle, root = Path(state_dir).resolve(), Path(evidence_dir).resolve(), Path(candidate_root).resolve()
    result: dict = dict(valid=False, errors=[], provider_status='UNKNOWN',
                  scope='LOCAL_ARTIFACT_INTEGRITY_NOT_PLATFORM_ATTESTATION')
    now = now or datetime.now(timezone.utc)
    def timestamp(value):
        if not isinstance(value, str):
            raise ValueError('Missing runner timestamp')
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.tzinfo is None or stamp > now or now - stamp > timedelta(days=30):
            raise ValueError('Future, expired or timezone-less execution')
        return stamp
    def artifact(item):
        if not isinstance(item, dict) or not isinstance(item.get('ref'), str):
            raise ValueError('Missing durable artifact reference')
        rel = Path(item['ref'])
        target = (bundle / rel).resolve()
        if rel.is_absolute() or '..' in rel.parts or not target.is_relative_to(bundle) or not target.is_file():
            raise ValueError('Missing or escaping durable artifact')
        content = target.read_bytes()
        if not content or hashlib.sha256(content).hexdigest() != item.get('sha256'):
            raise ValueError('Empty artifact or content hash mismatch')
        return content
    def execution(item, recorded):
        data = json.loads(artifact(item))
        command = data.get('command')
        cwd = data.get('cwd')
        if (not isinstance(command, list) or not command or not all(isinstance(p, str) and p.strip() for p in command)
                or type(data.get('exit_code')) is not int or data['exit_code'] != 0
                or not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).is_dir()):
            raise ValueError('Invalid argv/cwd/exit execution record')
        start, end = timestamp(data.get('started_at')), timestamp(data.get('completed_at'))
        if start > end or end > recorded:
            raise ValueError('Invalid execution interval')
        artifact(data.get('command_source'))
        artifact(data.get('output'))
        origin = data.get('command_source_path')
        if not isinstance(origin, str) or not Path(origin).is_absolute():
            raise ValueError('Missing command source origin')
        resolved_argv = {str((Path(cwd) / p).resolve()) for p in command[1:] if not p.startswith('-')}
        if str(Path(origin).resolve()) not in resolved_argv:
            raise ValueError('Command not bound to durable command source')
        return data, start, end
    try:
        manifest = bundle / 'live-e2e.json'
        if not manifest.resolve().is_relative_to(bundle):
            raise ValueError('Live manifest escapes explicit bundle')
        evidence = json.loads(manifest.read_text())
        if evidence.get('schema_version') != 2 or evidence.get('verdict') != 'PASS':
            raise ValueError('Legacy or non-PASS live evidence')
        recorded = timestamp(evidence.get('recorded_at'))
        if evidence.get('candidate_root') != str(root) or evidence.get('state_dir') != str(state):
            raise ValueError('Explicit candidate/state mismatch')
        if (evidence.get('fingerprint_version') != FINGERPRINT_VERSION
                or not dependency_context_valid(evidence.get('dependency_context'), runner_paths=['autonomous-multi-agent/tests/run_validation.py'])):
            raise ValueError('STALE fingerprint version or pack/runner dependencies')
        if evidence.get('candidate_fingerprint') != compute_candidate_fingerprint(root, state):
            raise ValueError('STALE candidate fingerprint')
        children = evidence.get('children')
        if not isinstance(children, list) or len(children) < 2:
            raise ValueError('Need two durable child records')
        sessions, tasks, changed = set(), set(), set()
        for child in children:
            session, task = child.get('session_id'), child.get('task_id')
            if not isinstance(session, str) or not session.strip() or not isinstance(task, str) or not task.strip() or session in sessions or task in tasks:
                raise ValueError('Missing or duplicate child session/task')
            sessions.add(session); tasks.add(task)
            artifact(child.get('transcript'))
            completion = json.loads(artifact(child.get('completion')))
            files = child.get('changed_files')
            if (not isinstance(files, list) or not files or len(set(files)) != len(files)
                    or completion.get('session_id') != session or completion.get('task_id') != task
                    or completion.get('status') != 'COMPLETED' or completion.get('changed_files') != files):
                raise ValueError('Completion/source lineage mismatch')
            hashed_files = child.get('changed_artifacts')
            if not isinstance(hashed_files, list) or len(hashed_files) != len(files):
                raise ValueError('Every changed source requires durable content hash')
            for item in hashed_files:
                artifact(item)
            if {item['ref'] for item in hashed_files} != set(files):
                raise ValueError('Changed source/hash scopes differ')
            resolved_files = set()
            for name in files:
                rel = Path(name)
                target = (bundle / rel).resolve()
                if rel.is_absolute() or '..' in rel.parts or not target.is_relative_to(bundle) or not target.is_file():
                    raise ValueError('Missing or escaping changed source')
                resolved_files.add(target)
            if changed & resolved_files:
                raise ValueError('Actual output file scopes overlap')
            changed.update(resolved_files)
            run, start, end = execution(child.get('execution'), recorded)
            replay, replay_start, _ = execution(child.get('parent_replay'), recorded)
            if replay_start < end or any(run.get(k) != replay.get(k) for k in ('command', 'cwd', 'command_source_path', 'command_source', 'output', 'exit_code')):
                raise ValueError('Parent replay not bound to child command/source/output')
            if (bundle / run['command_source']['ref']).resolve() not in resolved_files:
                raise ValueError('Executed source missing from actual changed scope')
        dispatch = json.loads(artifact(evidence.get('dispatch')))
        if (dispatch.get('tool') != 'delegate_task' or not dispatch.get('batch_id')
                or not isinstance(dispatch.get('child_session_ids'), list)
                or len(dispatch['child_session_ids']) != len(sessions) or set(dispatch['child_session_ids']) != sessions):
            raise ValueError('Dispatch/child lineage mismatch')
        result.update(valid=True, children_count=len(children), record_ref=str(manifest))
    except ValueError as exc:
        result['errors'].append('INVALID/STALE: ' + str(exc))
    except (OSError, TypeError, KeyError, AttributeError):
        result['errors'].append('MISSING/INVALID durable live bundle reference or structure; preserve history and rerun real fan-out')
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="multi-agent control-plane validation (A-class)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--live-e2e", action="store_true",
                    help="Validate one explicit durable fan-out bundle (no spawning/history scan). "
                         "Missing, invalid or stale records exit 3; integrity is not identity attestation.")
    ap.add_argument("--candidate-root", type=Path, default=None,
                    help="candidate root whose gate-enforcer fingerprint must match live evidence")
    ap.add_argument("--state-dir", type=Path, help="Explicit current external workflow evidence state")
    ap.add_argument("--evidence-dir", type=Path, help="Explicit durable bundle containing live-e2e.json; no history scan")
    args = ap.parse_args()

    if args.live_e2e:
        if args.state_dir is None or args.evidence_dir is None:
            result: dict = dict(valid=False, errors=['Live E2E requires explicit --state-dir and --evidence-dir'],
                          provider_status='UNKNOWN', scope='LOCAL_ARTIFACT_INTEGRITY_NOT_PLATFORM_ATTESTATION')
        else:
            result = validate_live_bundle(args.state_dir, args.evidence_dir, args.candidate_root or HERE.parents[1])
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print('LIVE-E2E: ' + ('LOCAL_RECORD_VALID' if result['valid'] else 'MISSING/INVALID/STALE'))
            print('Integrity only; no platform identity, native enforcement, customer or soak attestation.')
            for error in result['errors']:
                print(error)
        return 0 if result['valid'] else 3

    results = checks()
    failed = [name for name, ok, _ in results if not ok]
    if args.json:
        print(json.dumps({
            "total": len(results),
            "passed": len(results) - len(failed),
            "failed": failed,
        }, indent=2))
    else:
        print(f"Multi-Agent Control-Plane Validation: {len(results) - len(failed)}/{len(results)}")
        for name, ok, detail in results:
            status = "PASS" if ok else "FAIL"
            print(f"  {status} {name}")
            if not ok and detail:
                for line in detail.strip().splitlines()[-3:]:
                    print(f"        {line[:120]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
