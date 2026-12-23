#!/usr/bin/env python3
from __future__ import annotations
"""
Pre-dispatch conflict validator for autonomous multi-agent orchestration.

Reads a plan.json and validates that parallel-eligible tasks have no file surface
overlap, shared database tables, API contract conflicts, or shared fixture/mock
dependencies that would cause merge conflicts if executed concurrently.

Usage:
  python3 pre_dispatch_validator.py <plan.json>                    # validate all tasks
  python3 pre_dispatch_validator.py <plan.json> --phase 1          # validate specific phase
  python3 pre_dispatch_validator.py <plan.json> --json             # JSON output for automation

Exit codes:
  0 — all parallel groups pass, no conflicts
  1 — conflicts detected (outputs conflict matrix)
  2 — plan.json malformed or missing required fields
"""

import json
import subprocess
import sys
import os
import argparse
from pathlib import Path
from collections import defaultdict


def _resolve_python() -> str:
    """Resolve a Python 3.10+ interpreter without hardcoding paths."""
    import shutil
    candidates = [
        sys.executable,
        "/opt/homebrew/bin/python3.11",
        "/usr/local/bin/python3.11",
        "/usr/bin/python3.11",
        "/opt/homebrew/bin/python3.12",
        "/usr/local/bin/python3.12",
        "/opt/homebrew/bin/python3.13",
        "/usr/local/bin/python3.13",
    ]
    # Generic `python3` is a LAST-RESORT fallback, not a first choice: on macOS
    # it often resolves to the system 3.9.6, which crashes scripts using 3.10+
    # syntax (`list[str] | None`).  Appending (not inserting at front) keeps
    # sys.executable and the explicit 3.11+ candidates ahead of it.
    generic = shutil.which("python3")
    if generic:
        candidates.append(generic)
    for c in candidates:
        if not c or not __import__("os").path.exists(c):
            continue
        # Verify the candidate actually supports 3.10+ (reject 3.9.x).
        try:
            _v = subprocess.run(
                [c, "-c",
                 "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"],
                capture_output=True, timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if _v.returncode == 0:
            return c
    return sys.executable  # fallback to current interpreter


def _parse_git_args(argv: list[str]) -> tuple[bool, str | None]:
    """Parse --git-diff and optional --project-root from argv."""
    git_diff = False
    project_root = None
    for i, arg in enumerate(argv):
        if arg == "--git-diff":
            git_diff = True
        elif arg == "--project-root" and i + 1 < len(argv):
            project_root = argv[i + 1]
    return git_diff, project_root


def git_diff_verify(tasks: list[dict], project_root: str | None = None,
                    base_branch: str = "HEAD~1") -> dict:
    """Cross-check plan-declared file surfaces against actual git diff.

    Returns dict with:
      - declared_not_changed: files in task plans but NOT in git diff
      - changed_not_declared: files in git diff but NOT in any task plan
      - all_declared: union of all declared file surfaces
      - all_changed: files actually changed per git diff
      - verdict: "CLEAN" | "MISMATCH"
    """
    cwd = project_root or os.getcwd()

    # Get actual git diff files
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", base_branch],
            capture_output=True, text=True, cwd=cwd, timeout=30
        )
        changed_files = set(f.strip() for f in result.stdout.split("\n") if f.strip())
    except (subprocess.TimeoutExpired, OSError, FileNotFoundError):
        return {
            "declared_not_changed": [],
            "changed_not_declared": [],
            "all_declared": [],
            "all_changed": [],
            "verdict": "SKIP (git unavailable)",
        }

    # Collect all declared file surfaces
    declared = set()
    for t in tasks:
        for field in ("files", "changed_files", "file_surface", "touches"):
            items = t.get(field, [])
            if isinstance(items, list):
                declared.update(items)
            elif isinstance(items, str):
                declared.add(items)

    declared_not_changed = sorted(declared - changed_files)
    changed_not_declared = sorted(changed_files - declared)

    return {
        "declared_not_changed": declared_not_changed,
        "changed_not_declared": changed_not_declared,
        "all_declared": sorted(declared),
        "all_changed": sorted(changed_files),
        "verdict": "CLEAN" if not changed_not_declared else "MISMATCH",
    }


def load_plan(path: str) -> dict:
    """Load and validate plan.json."""
    if not os.path.exists(path):
        print(f"ERROR: plan.json not found at {path}", file=sys.stderr)
        sys.exit(2)

    with open(path) as f:
        try:
            plan = json.load(f)
        except json.JSONDecodeError as e:
            print(f"ERROR: invalid JSON in {path}: {e}", file=sys.stderr)
            sys.exit(2)

    if "tasks" not in plan:
        print("ERROR: plan.json missing 'tasks' array", file=sys.stderr)
        sys.exit(2)

    return plan


def extract_file_surfaces(task: dict) -> set:
    """Extract file paths from task definition. Handles multiple field names."""
    surfaces = set()
    for field in ("files", "changed_files", "file_surface", "touches"):
        if field in task:
            items = task[field]
            if isinstance(items, list):
                surfaces.update(items)
            elif isinstance(items, str):
                surfaces.add(items)
    return surfaces


def extract_db_tables(task: dict) -> set:
    """Extract database table references."""
    tables = set()
    for field in ("db_tables", "tables", "migrations"):
        if field in task:
            items = task[field]
            if isinstance(items, list):
                tables.update(items)
            elif isinstance(items, str):
                tables.add(items)
    return tables


def extract_api_contracts(task: dict) -> set:
    """Extract API contract references."""
    contracts = set()
    for field in ("api_contracts", "endpoints", "routes"):
        if field in task:
            items = task[field]
            if isinstance(items, list):
                contracts.update(items)
            elif isinstance(items, str):
                contracts.add(items)
    return contracts


def extract_fixtures(task: dict) -> set:
    """Extract shared test fixture/mock references."""
    fixtures = set()
    for field in ("fixtures", "mocks", "test_fixtures", "shared_state"):
        if field in task:
            items = task[field]
            if isinstance(items, list):
                fixtures.update(items)
            elif isinstance(items, str):
                fixtures.add(items)
    return fixtures


def check_conflicts(tasks: list) -> list:
    """Check all pairwise parallel task combinations for conflicts."""
    conflicts = []
    parallel_tasks = [t for t in tasks if t.get("parallel_eligible", False)]

    for i in range(len(parallel_tasks)):
        for j in range(i + 1, len(parallel_tasks)):
            t_a = parallel_tasks[i]
            t_b = parallel_tasks[j]
            tid_a = t_a.get("id", f"task_{i}")
            tid_b = t_b.get("id", f"task_{j}")

            # File surface overlap
            files_a = extract_file_surfaces(t_a)
            files_b = extract_file_surfaces(t_b)
            file_overlap = files_a & files_b
            if file_overlap:
                conflicts.append({
                    "type": "file_overlap",
                    "severity": "BLOCKER",
                    "tasks": [tid_a, tid_b],
                    "detail": sorted(file_overlap),
                    "recommendation": (
                        f"Serialize {tid_a} and {tid_b} or split file surfaces. "
                        f"Shared files: {sorted(file_overlap)}"
                    )
                })

            # Database table overlap
            tables_a = extract_db_tables(t_a)
            tables_b = extract_db_tables(t_b)
            table_overlap = tables_a & tables_b
            if table_overlap:
                conflicts.append({
                    "type": "db_table_overlap",
                    "severity": "BLOCKER",
                    "tasks": [tid_a, tid_b],
                    "detail": sorted(table_overlap),
                    "recommendation": (
                        f"Serialize {tid_a} and {tid_b} or add migration ordering. "
                        f"Shared tables: {sorted(table_overlap)}"
                    )
                })

            # API contract conflict
            apis_a = extract_api_contracts(t_a)
            apis_b = extract_api_contracts(t_b)
            api_overlap = apis_a & apis_b
            if api_overlap:
                conflicts.append({
                    "type": "api_contract_conflict",
                    "severity": "WARNING",
                    "tasks": [tid_a, tid_b],
                    "detail": sorted(api_overlap),
                    "recommendation": (
                        f"Both {tid_a} and {tid_b} modify the same API contract. "
                        f"Define interface contract before parallel dispatch. "
                        f"Shared endpoints: {sorted(api_overlap)}"
                    )
                })

            # Shared fixture/mock conflict
            fixtures_a = extract_fixtures(t_a)
            fixtures_b = extract_fixtures(t_b)
            fixture_overlap = fixtures_a & fixtures_b
            if fixture_overlap:
                conflicts.append({
                    "type": "fixture_overlap",
                    "severity": "WARNING",
                    "tasks": [tid_a, tid_b],
                    "detail": sorted(fixture_overlap),
                    "recommendation": (
                        f"Both {tid_a} and {tid_b} depend on the same test fixtures. "
                        f"These may change during parallel execution. Run serialized "
                        f"or extract shared fixtures before dispatch. "
                        f"Shared fixtures: {sorted(fixture_overlap)}"
                    )
                })

    return conflicts


def format_report(conflicts: list, total_tasks: int, parallel_count: int, as_json: bool = False) -> str:
    """Format the conflict report."""
    if as_json:
        return json.dumps({
            "verdict": "PASS" if not any(c["severity"] == "BLOCKER" for c in conflicts) else "BLOCKED",
            "total_tasks": total_tasks,
            "parallel_tasks": parallel_count,
            "conflicts": conflicts,
            "blockers": len([c for c in conflicts if c["severity"] == "BLOCKER"]),
            "warnings": len([c for c in conflicts if c["severity"] == "WARNING"]),
        }, indent=2)

    lines = [
        "=" * 60,
        "PRE-DISPATCH CONFLICT VALIDATOR",
        "=" * 60,
        f"Total tasks:        {total_tasks}",
        f"Parallel-eligible:  {parallel_count}",
        f"Conflicts found:    {len(conflicts)}",
    ]

    if not conflicts:
        lines.append("")
        lines.append("VERDICT: CLEAN — all parallel groups safe to dispatch.")
        return "\n".join(lines)

    blockers = [c for c in conflicts if c["severity"] == "BLOCKER"]
    warnings = [c for c in conflicts if c["severity"] == "WARNING"]

    if blockers:
        lines.append(f"\nBLOCKERS ({len(blockers)}):")
        for b in blockers:
            lines.append(f'  [{b["type"]}] {b["tasks"][0]} <-> {b["tasks"][1]}')
            for d in b["detail"]:
                lines.append(f"    * {d}")
            lines.append(f'    -> {b["recommendation"]}')

    if warnings:
        lines.append(f"\nWARNINGS ({len(warnings)}):")
        for w in warnings:
            lines.append(f'  [{w["type"]}] {w["tasks"][0]} <-> {w["tasks"][1]}')
            for d in w["detail"]:
                lines.append(f"    * {d}")
            lines.append(f'    -> {w["recommendation"]}')

    if blockers:
        lines.append(f"\nVERDICT: BLOCKED — {len(blockers)} blocker(s) must be resolved before parallel dispatch.")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Pre-dispatch conflict validator for autonomous multi-agent orchestration.",
        epilog="Exit: 0=no conflicts, 1=conflicts detected, 2=plan.json malformed."
    )
    parser.add_argument("plan_file", nargs="?", default=".hermes/state/plan.json",
                        help="Path to plan.json (default: .hermes/state/plan.json)")
    parser.add_argument("--phase", type=int, help="Validate only a specific phase")
    parser.add_argument("--json", action="store_true", help="JSON output for automation")
    parser.add_argument("--git-diff", action="store_true", help="Compare against git diff")
    parser.add_argument("--project-root", help="Project root for git operations")

    args = parser.parse_args()
    plan_path = args.plan_file
    phase_filter = args.phase
    json_output = args.json
    git_diff = args.git_diff
    project_root = args.project_root

    if not os.path.exists(plan_path):
        print(f"ERROR: plan.json not found at {plan_path}", file=sys.stderr)
        sys.exit(2)

    plan = load_plan(plan_path)
    tasks = plan["tasks"]
    if phase_filter is not None:
        tasks = [t for t in tasks if t.get("phase", 1) == phase_filter]

    parallel_tasks = [t for t in tasks if t.get("parallel_eligible", False)]
    conflicts = check_conflicts(tasks)

    output_lines = [format_report(conflicts, len(tasks), len(parallel_tasks), as_json=json_output)]

    # Git diff verification
    if git_diff:
        diff_result = git_diff_verify(tasks, project_root)
        if json_output:
            output_lines.append(json.dumps({"git_diff": diff_result}, indent=2))
        else:
            changed_not_declared = diff_result.get("changed_not_declared", [])
            declared_not_changed = diff_result.get("declared_not_changed", [])
            if diff_result["verdict"] == "SKIP (git unavailable)":
                output_lines.append("\n[git-diff] SKIP: git not available in this environment.")
            elif changed_not_declared:
                output_lines.append(f"\n⚠️  GIT DIFF MISMATCH: {len(changed_not_declared)} changed file(s) not declared in plan:")
                for f in changed_not_declared:
                    output_lines.append(f"    {f}")
                output_lines.append("  → These files were modified but are not claimed by any task!")
            elif declared_not_changed:
                output_lines.append(f"\n⚠️  PLAN DRIFT: {len(declared_not_changed)} declared file(s) not in git diff:")
                for f in declared_not_changed[:10]:
                    output_lines.append(f"    {f}")
                if len(declared_not_changed) > 10:
                    output_lines.append(f"    ... and {len(declared_not_changed) - 10} more")
            else:
                output_lines.append("\n[git-diff] CLEAN: all changed files match plan declarations.")

    print("\n".join(output_lines))

    # Exit code: 1 if blockers exist, 0 otherwise
    has_blockers = any(c["severity"] == "BLOCKER" for c in conflicts)

    # ── L1.5 Hard Check: Plan Guardrail (cycles/AC/injection) ──
    # Overlap is owned by the conflict matrix above — pass --categories without
    # 'overlap' so it is not checked twice (consistent with dispatch-check.sh).
    _script_dir = Path(__file__).resolve().parent
    _guardrail_script = _script_dir / "plan_guardrail.py"

    if _guardrail_script.exists():
        import subprocess as _sp
        _python = _resolve_python()
        _gr = _sp.run(
            [_resolve_python(), str(_guardrail_script), "check",
             "--plan-file", plan_path, "--json",
             "--categories", "cycles,orphans,ac_completeness,handoff_hooks,injection,injection_semantic"],
            capture_output=True, text=True, timeout=30,
        )
        try:
            _gr_data = json.loads(_gr.stdout)
            _gr_blockers = _gr_data.get("blockers", 0)
            _gr_warnings = _gr_data.get("warnings", 0)
        except json.JSONDecodeError:
            _gr_blockers = 1  # fail-safe: if we can't parse, assume blocked
            _gr_warnings = 0

        if _gr_warnings > 0:
            print(f"\n⚠️  PLAN GUARDRAIL: {_gr_warnings} warning(s) (non-blocking)")
        if _gr_blockers > 0:
            print(f"\n🔒 PLAN GUARDRAIL: BLOCKED ({_gr_blockers} blocker(s))")
            print("   Fix plan issues before dispatching subagents.")
            sys.exit(1)

    # ── Auto-record: Daily Work Log ──
    # Auto-record completed tasks to daily log after successful validation.
    _daily_log_script = _script_dir / "daily_log.py"
    if _daily_log_script.exists():
        _tasks_dir = Path(plan_path).parent / "tasks"
        if _tasks_dir.exists():
            _python = _resolve_python()
            for _task_file in _tasks_dir.glob("*.json"):
                if _task_file.name.startswith("."):
                    continue
                import subprocess as _sp2
                _sp2.run(
                    [_python, str(_daily_log_script), "auto",
                     "--task-json", str(_task_file), "--log-dir",
                     str(Path(plan_path).parent / "daily")],
                    capture_output=True, timeout=10,
                )

    sys.exit(1 if has_blockers else 0)


if __name__ == "__main__":
    main()
