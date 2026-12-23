#!/usr/bin/env python3
from __future__ import annotations

"""Validate route entry conditions from the canonical route-contracts.json."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from route_contracts import load_route_contracts, read_context, resolve_mode_contract, dependency_context


STATE_DIR = Path(".hermes/state")
MANIFEST = load_route_contracts()
ROUTES = MANIFEST["routes"]


def _get_git_diff_stats(cwd: Path | str | None = None) -> dict:
    """Include tracked, untracked and binary changes; failed discovery is UNKNOWN."""
    unknown = {"status": "UNKNOWN", "files": 0, "lines": 0, "files_list": [], "binary_files": []}
    try:
        diff = subprocess.run(["git", "diff", "--numstat", "-z", "HEAD"], cwd=cwd, capture_output=True, timeout=10)
        extra = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=cwd, capture_output=True, timeout=10)
        root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, timeout=10)
        if any(result.returncode != 0 for result in (diff, extra, root)):
            return unknown
        def decode(value):
            return value.decode("utf-8", "surrogateescape") if isinstance(value, bytes) else value
        files, binary, total = set(), set(), 0
        records = iter(decode(diff.stdout).split("\0"))
        for record in records:
            if not record:
                continue
            parts = record.split("\t", 2)
            if len(parts) != 3:
                return unknown
            added, deleted, name = parts
            if not name:  # -z rename has old and new path records
                files.add(next(records))
                name = next(records)
            files.add(name)
            if added == "-" or deleted == "-":
                binary.add(name)
            else:
                total += int(added) + int(deleted)
        repo = Path(decode(root.stdout).strip())
        for name in decode(extra.stdout).split("\0"):
            if not name:
                continue
            files.add(name)
            content = (repo / name).read_bytes()
            if b"\0" in content:
                binary.add(name)
            else:
                total += len(content.splitlines())
        return {"status": "KNOWN", "files": len(files), "lines": total, "files_list": sorted(files), "binary_files": sorted(binary)}
    except (subprocess.TimeoutExpired, OSError, ValueError, StopIteration):
        return unknown


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def data_quality_skip(state_dir: Path) -> bool:
    data = _json(state_dir / "release-packet.json").get("data_quality", {})
    return bool(isinstance(data, dict) and data.get("status") == "SKIPPED"
                and isinstance(data.get("reason"), str) and data["reason"].strip()
                and data.get("no_data_artifacts_changed") is True)


def _tdd_argv(value: object) -> bool:
    from gate_enforcer import PLACEHOLDER_TERMS
    return bool(isinstance(value, list) and value
                and all(isinstance(item, str) and item.strip()
                        and item.strip().lower() not in PLACEHOLDER_TERMS for item in value))


def _tdd_path(state_dir: Path, reference: object) -> Path | None:
    if not isinstance(reference, str) or not reference.strip():
        return None
    relative = Path(reference)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    path = state_dir / relative
    try:
        if any(part.is_symlink() for part in (path, *path.parents)):
            return None
        path = path.resolve()
        return path if state_dir.resolve() in path.parents and path.is_file() else None
    except (OSError, RuntimeError):
        return None


def _tdd_execution(state_dir: Path, reference: object, *, red: bool) -> dict:
    """Verify runner output integrity; never execute commands supplied in records.

    Local records are runner provenance, not platform identity attestation.
    """
    from gate_enforcer import _substantive_evidence
    path = _tdd_path(state_dir, reference)
    if not path:
        return {}
    data = _json(path)
    exit_code = data.get("exit_code")
    if type(exit_code) is not int or (exit_code <= 0 if red else exit_code != 0):
        return {}
    cwd = data.get("cwd")
    if not (_tdd_argv(data.get("command")) and isinstance(cwd, str)
            and Path(cwd).is_absolute() and Path(cwd).is_dir()):
        return {}
    record_state = path.parent
    output = _tdd_path(record_state, data.get("output_ref"))
    if not output:
        return {}
    if data.get("schema_version") == 3:
        # The runner's internal refs belong to its actual packet directory.
        # Preflight them here so lineage cannot follow symlink aliases.
        references = [data.get("task_ref"), data.get("plan_ref")]
        if not red:
            references.append(data.get("red_ref"))
        snapshot, sources = data.get("source_snapshot_ref"), data.get("source_before")
        if not isinstance(snapshot, str) or not isinstance(sources, dict) or not sources:
            return {}
        if not all(isinstance(name, str) for name in sources):
            return {}
        references.extend(str(Path(snapshot) / name) for name in sources)
        if not all(_tdd_path(record_state, ref) for ref in references):
            return {}
    try:
        content = output.read_bytes()
    except OSError:
        return {}
    return data if (content and data.get("output_sha256") == hashlib.sha256(content).hexdigest()
                    and _substantive_evidence(content.decode("utf-8", "replace"))) else {}


def tdd_valid(state_dir: Path, mode: str, stage: str = "exit", *, candidate_root: Path | None = None) -> bool:
    data = _json(state_dir / "tdd.json")
    status = data.get("status")
    if status in ("RED", "PASS", "GREEN"):
        if stage == "implementation" and status != "RED":
            return False
        if not _tdd_argv(data.get("green_command")):
            return False
        red = _tdd_execution(state_dir, data.get("red_ref"), red=True)
        if not red:
            return False
        if candidate_root is not None and Path(red["cwd"]).resolve() != candidate_root.resolve():
            return False
        if status == "RED":
            return stage == "implementation" and _tdd_argv(data.get("green_command"))
        green = _tdd_execution(state_dir, data.get("green_ref"), red=False)
        if not (green and green["cwd"] == red["cwd"] and green["command"] == data["green_command"]):
            return False
        from importlib.util import spec_from_file_location, module_from_spec
        runner_path = Path(__file__).resolve().parents[2] / "final-verification/scripts/green_contract_validator.py"
        spec = spec_from_file_location("tdd_lineage_runner", runner_path)
        if spec is None or spec.loader is None:
            return False
        runner = module_from_spec(spec)
        spec.loader.exec_module(runner)
        red_path = _tdd_path(state_dir, data["red_ref"])
        green_path = _tdd_path(state_dir, data["green_ref"])
        return bool(red_path and green_path
                    and runner.validate_tdd_lineage(red_path.parent, red, red=True)
                    and runner.validate_tdd_lineage(green_path.parent, green))
    waiver = data.get("waiver", {})
    # Implementation entry is RED-only unless the selected overlay mode declares a
    # structured TDD skip (doc-only, ops-change, perf-only, data-mutation, refactor).
    # Without this guard a hand-filled waiver replaced RED in the default mode too,
    # which contradicted this validator's own rejection text.
    if stage == "implementation":
        manifest = MANIFEST or load_route_contracts()
        mode_contract = manifest.get("modes", {}).get(mode) if isinstance(manifest, dict) else None
        if not (isinstance(mode_contract, dict) and mode_contract.get("tdd_skip_requires_structured_waiver") is True):
            return False
    return bool(data.get("status") == "SKIPPED" and isinstance(waiver, dict)
                and waiver.get("reason") and waiver.get("approved_by")
                and (mode != "refactor" or (waiver.get("behavior_preserving") is True and waiver.get("no_api_change") is True)))


_SURFACE_TOKEN_SPLIT = re.compile(r"[^a-z0-9]+")
# A bare pattern matches a path token (or a token containing it) so renamed
# surfaces such as `AuthService.ts` still count. These tokens are the declared
# benign words that made substring matching refuse ordinary files.
_SURFACE_TOKEN_EXCEPTIONS = {
    # Prose words only. `authority`/`authorities` stay surfaces: they are the auth
    # model in Java/Spring candidates (Authority.java, authorities.yml), so
    # excluding them would quietly stop refusing a real auth surface.
    "auth": {"author", "authors", "authoring", "authored", "authoritative"},
}


def _surface_match(files: list[str], patterns: list[str]) -> list[str]:
    matches: list[str] = []
    for name in files:
        lowered = name.lower()
        tokens = [token for token in _SURFACE_TOKEN_SPLIT.split(lowered) if token]
        for pattern in patterns:
            needle = pattern.lower()
            if "/" in needle:  # compound surface such as database/migration
                hit = needle in lowered
            else:
                exceptions = _SURFACE_TOKEN_EXCEPTIONS.get(needle, set())
                hit = any(needle in token and token not in exceptions for token in tokens)
            if hit:
                matches.append(f"{name} (matches '{pattern}')")
    return matches


def validate_lane(lane: str, state_dir: Path = STATE_DIR, git_diff: dict | None = None, stage: str = "classification", mode: str | None = None, *, candidate_root: Path | None = None) -> dict:
    global MANIFEST, ROUTES
    MANIFEST = load_route_contracts()
    ROUTES = MANIFEST["routes"]
    if not isinstance(lane, str) or lane not in ROUTES:
        return {"valid": False, "lane": None, "contract": {}, "state": {}, "errors": [f"Unknown lane in explicit; expected one of {list(ROUTES)}"], "warnings": []}
    contract = ROUTES[lane]
    entry = contract["entry"]
    errors: list[str] = []
    warnings: list[str] = []
    if stage not in MANIFEST["stages"]:
        return {"valid": False, "errors": [f"Unknown stage in explicit; expected one of {MANIFEST['stages']}"]}
    plan = _json(state_dir / "plan.json")
    mode_source = "explicit" if mode is not None else "plan" if "mode" in plan else "default"
    if lane == "fast":
        from gate_enforcer import resolve_fast_mode
        requested_mode = mode if mode is not None else plan.get("mode")
        mode, mode_errors = resolve_fast_mode(state_dir, mode, include_verification=(stage == "exit"))
        errors.extend(mode_errors)
        if isinstance(requested_mode, str) and MANIFEST["modes"].get(requested_mode, {}).get("kind") == "overlay":
            mode = requested_mode  # Reject incompatible overlays without repairing the token.
    else:
        mode = mode if mode is not None else plan.get("mode", "standard")
    try:
        resolve_mode_contract(lane, mode, stage, MANIFEST)
    except ValueError as exc:
        errors.extend((str(exc), f"Invalid mode in {mode_source}; expected registered modes {list(MANIFEST['modes'])}"))
    diff = git_diff if git_diff is not None else _get_git_diff_stats(candidate_root)
    if lane in {"fast", "lean", "exploratory"} and diff.get("status") == "UNKNOWN":
        errors.append("Git change scope UNKNOWN; cannot prove bounded lane eligibility")
    if lane == "fast" and diff.get("binary_files"):
        errors.append("Binary changes cannot be assigned a bounded line scope for fast")
    context, context_error = read_context(state_dir / "context.yaml")
    if context_error and context_error not in errors:
        errors.append(context_error)

    if "max_diff_lines" in entry and diff["lines"] > entry["max_diff_lines"]:
        errors.append(f"Diff too large: {diff['lines']} lines (max {entry['max_diff_lines']} for {lane} lane)")
    if "forbidden_surfaces" in entry:
        matches = _surface_match(diff.get("files_list", []), entry["forbidden_surfaces"])
        if matches:
            errors.append(f"Forbidden surfaces touched in {lane} lane: {', '.join(matches)}")
    if "max_files" in entry and diff["files"] > entry["max_files"]:
        errors.append(f"Too many files: {diff['files']} (max {entry['max_files']} for {lane} lane)")

    needs_implementation = stage in {"implementation", "release", "exit"}
    if needs_implementation:
        if entry.get("requires_spec_lite") and not any((state_dir / name).is_file() for name in ("spec.md", "spec-lite.md")):
            errors.append("lean lane requires spec-lite (spec.md or spec-lite.md)")
        if entry.get("requires_design_spec") and not (state_dir / "spec.md").is_file():
            errors.append("full lane requires design spec (spec.md)")
        if entry.get("requires_task_plan") and not _json(state_dir / "plan.json"):
            errors.append("Task plan required (plan.json)")
        if entry.get("requires_tdd") and not tdd_valid(state_dir, mode, stage, candidate_root=candidate_root):
            errors.append("TDD requires executed RED plus GREEN argv at implementation; verified RED/GREEN or structured waiver at release/exit (tdd.json)")
    if entry.get("requires_keep_discard"):
        warnings.append("Exploratory closeout must record keep/discard/next")
    if entry.get("time_box_hours"):
        warnings.append(f"Exploratory lane time-box: {entry['time_box_hours']}h")
    if entry.get("requires_incident_id") and not context.get("incident_id"):
        errors.append("Hotfix lane requires incident_id in context.yaml")
    if entry.get("severity_minimum") and context.get("incident_severity") not in {"SEV0", "SEV1"}:
        errors.append("Hotfix lane requires incident_severity in context; expected SEV0 or SEV1")
    if stage in {"release", "exit"}:
        if entry.get("requires_llm_eval") and not any((state_dir / "evaluations").glob("*")):
            errors.append("ai_release lane requires LLM evaluation evidence")
        if entry.get("requires_safety_gate") and not any((state_dir / name).is_file() for name in ("safety-gate.md", "safety-gate.json")):
            errors.append("ai_release lane requires safety gate approval")
        if entry.get("requires_data_quality") and not data_quality_skip(state_dir) and not any((state_dir / name).is_file() for name in ("data-quality.md", "data-quality.json")):
            errors.append("ai_release lane requires data quality review or structured no-data SKIPPED")

    if stage == "release" and lane == "ai_release":
        from gate_enforcer import _phase_result
        evaluations = list((state_dir / "evaluations").glob("*.json"))
        if not evaluations or not all(_phase_result(path.parent, path.stem, {"PASS", "GO"}) for path in evaluations):
            errors.append("AI release requires explicit passing evaluation results")
        if not _phase_result(state_dir, "safety-gate", {"PASS", "GO"}):
            errors.append("AI release safety gate is not GO/PASS")
        if not data_quality_skip(state_dir) and not _phase_result(state_dir, "data-quality", {"PASS", "PASS-WITH-CONDITIONS"}):
            errors.append("AI release data quality gate is not passing or lawfully skipped")

    if stage == "exit":
        from gate_enforcer import check_gates
        candidate_root = candidate_root or (state_dir.resolve().parents[1] if state_dir.name == "state" and state_dir.parent.name == ".hermes" else Path.cwd())
        completed = check_gates(lane, state_dir, candidate_root, mode=mode) if lane == "fast" else check_gates(lane, state_dir, candidate_root)
        errors.extend(completed["errors"])
        if not completed["valid"] and not completed["errors"]:
            errors.append("Exit gates incomplete")

    task_files = list((state_dir / "tasks").glob("*.json")) if (state_dir / "tasks").exists() else []
    review_files = list((state_dir / "reviews").glob("*.json")) if (state_dir / "reviews").exists() else []
    return {
        "valid": not errors,
        "lane": lane,
        "stage": stage,
        "mode": mode if isinstance(mode, str) and mode in MANIFEST["modes"] else None,
        "contract": {"entry_conditions": entry, "gates": contract["gates"], "exit_criteria": contract["exit"]},
        "state": {"diff_files": diff["files"], "diff_lines": diff["lines"], "state_tasks": len(task_files), "state_reviews": len(review_files)},
        "errors": errors,
        "warnings": warnings,
        "dependency_context": dependency_context(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Lane contract validator")
    parser.add_argument("--lane", required=True, choices=list(ROUTES))
    parser.add_argument("--state-dir", default=str(STATE_DIR))
    parser.add_argument("--candidate-root", help="Explicit audited/experiment candidate root for external state evidence")
    parser.add_argument("--git-diff", action="store_true")
    parser.add_argument("--stage", choices=MANIFEST["stages"], default="classification")
    parser.add_argument("--mode", choices=list(MANIFEST["modes"]))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    candidate_root = Path(args.candidate_root) if args.candidate_root else None
    result = validate_lane(args.lane, Path(args.state_dir),
                           _get_git_diff_stats(candidate_root) if args.git_diff else None, args.stage, args.mode,
                           candidate_root=candidate_root)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Lane Contract: {result['lane'].upper()}")
        if result["contract"]:
            print(f"  Gates: {' → '.join(result['contract']['gates'])}")
            print(f"  Exit:  {result['contract']['exit_criteria']}")
        for warning in result["warnings"]:
            print(f"  WARN: {warning}")
        for error in result["errors"]:
            print(f"  FAIL: {error}")
    raise SystemExit(0 if result["valid"] else 1)


if __name__ == "__main__":
    main()
