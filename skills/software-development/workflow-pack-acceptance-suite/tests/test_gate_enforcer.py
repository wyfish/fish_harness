"""Regression tests for fail-closed gate-enforcer semantics."""
from __future__ import annotations

import json
import importlib.util
import hashlib
import hmac
import os
import subprocess
import sys
from pathlib import Path

import pytest


PACK = Path(__file__).resolve().parents[2]
ENFORCER = PACK / "workflow-shared-references/scripts/gate_enforcer.py"
TEST_GUARD_SECRET = "gate-enforcer-test-secret"


def load_enforcer():
    sys.path.insert(0, str(ENFORCER.parent))
    spec = importlib.util.spec_from_file_location("gate_enforcer_unit_test", ENFORCER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def signed_lane_event(route: str, project_root: Path) -> dict:
    from test_route_contract_enforcement import _lane_event
    return _lane_event(route, project_root, secret=TEST_GUARD_SECRET)


def review(reviewer: str, review_type: str, *, fingerprint: str = "candidate-1", verdict: str = "PASS") -> dict:
    evidence = {
        "independent": {
            "grep": "criterion -> source.py:1",
            "compile": "python compile completed without errors",
            "logic": "boundary analysis confirmed expected behavior",
            "runtime": "focused runtime probe returned expected value",
        },
        "acceptance": {
            "acceptance_matrix": "criterion is satisfied by independent evidence",
            "independent_evidence_refs": ["independent"],
            "gap_checks": "no uncovered criterion or evidence conflict remains",
        },
        "quality": {
            "automated_checks_ref": "automated/test-evidence.json",
            "manual_findings": "simplicity coupling and maintainability reviewed",
            "risk_findings": "no unresolved dependency secret or security risk",
        },
    }[review_type]
    return {
        "reviewer": reviewer,
        "review_id": reviewer,
        "review_type": review_type,
        "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
        "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"],
        "primary_scope": "changed component implementation" if review_type == "independent" else None,
        "verdict": verdict,
        "candidate_fingerprint": fingerprint,
        "blocking_findings": 0,
        "evidence": evidence,
    }


def state(tmp_path: Path, *, observed: str = "L2", status: str = "COMPLETE", verdict: str = "SATISFIED") -> Path:
    root = tmp_path / ".hermes/state"
    (root / "tasks").mkdir(parents=True)
    (root / "reviews").mkdir()
    from test_route_contract_enforcement import _accepted_plan
    (root / "spec-lite.md").write_text("# Accepted fixture request\nThe source VALUE must remain integer 1.\n")
    (root / "plan.json").write_text(json.dumps(_accepted_plan("lean", plan_revision="current", implementer_id="local-implementer")))
    (root / "lane_event.json").write_text(json.dumps(signed_lane_event("lean", tmp_path)))
    (root / "tasks/task.json").write_text('{"status":"complete", "plan_revision":"current"}')
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    from green_fixture_helpers import candidate_command, SOURCE_CONTRACT
    candidate_command(tmp_path, SOURCE_CONTRACT)
    fingerprint = load_enforcer().compute_candidate_fingerprint(tmp_path, root)
    from test_route_contract_enforcement import _execution_record
    compile_ref = _execution_record(root, fingerprint, "compile", [sys.executable, "-c", "from pathlib import Path; compile(Path('source.py').read_text(), 'source.py', 'exec'); print('Source compilation completed without syntax errors')"])
    runtime_ref = _execution_record(root, fingerprint, "test-evidence", [sys.executable, "-c", "import runpy; assert runpy.run_path('source.py')['VALUE'] == 1; print('Runtime source value assertion completed successfully')"])
    for name, role in (("independent", "independent"), ("acceptance", "acceptance"), ("quality", "quality")):
        artifact = review(name, role, fingerprint=fingerprint)
        artifact["plan_revision"] = "current"
        if role == "independent":
            artifact["execution_refs"] = {"compile": compile_ref, "runtime": runtime_ref}
        (root / f"reviews/{name}.json").write_text(json.dumps(artifact))
    (root / "verification.json").write_text(json.dumps({
        "status": status,
        "verifier_id": "local-final-verifier",
        "verdict": verdict,
        "required_level": "L2",
        "observed_level": observed,
        "candidate_fingerprint": fingerprint,
    }))
    from test_route_contract_enforcement import _green_evidence
    _green_evidence(tmp_path, root, lane_id="gate-enforcer-lean")
    return root


def run(tmp_path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ENFORCER), "--route", "lean", "--json"],
        cwd=tmp_path, text=True, capture_output=True, check=False,
        env={**os.environ, "HERMES_WORKFLOW_GUARD_SECRET": TEST_GUARD_SECRET},
    )


def report(tmp_path: Path) -> tuple[subprocess.CompletedProcess, dict]:
    result = run(tmp_path)
    return result, json.loads(result.stdout)


def test_complete_valid_state_is_accepted(tmp_path: Path) -> None:
    state(tmp_path)
    result, data = report(tmp_path)
    assert result.returncode == 0
    assert data["valid"] is True
    assert data["checks"]["verification"] == "PASS (L2>=L2)"


def test_force_marked_lane_event_is_rejected_at_l2(tmp_path: Path) -> None:
    root = state(tmp_path)
    event = json.loads((root / "lane_event.json").read_text())
    event["router_engagement"] = "MISSING"
    (root / "lane_event.json").write_text(json.dumps(event))
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any("router engagement" in error or "signature" in error for error in data["errors"])


def test_forged_lane_event_signature_is_rejected_at_l2(tmp_path: Path) -> None:
    root = state(tmp_path)
    event = json.loads((root / "lane_event.json").read_text())
    event["task"] = "forged task"
    (root / "lane_event.json").write_text(json.dumps(event))
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any("HMAC" in error or "router engagement" in error for error in data["errors"])


def test_current_plan_ignores_superseded_task_and_review_history(tmp_path: Path) -> None:
    root = state(tmp_path)
    (root / "tasks" / "old.json").write_text(json.dumps({"status": "blocked", "plan_revision": "old"}))
    old = review("old", "independent")
    old.update({"status": "superseded", "plan_revision": "old"})
    (root / "reviews" / "old.json").write_text(json.dumps(old))
    result, data = report(tmp_path)
    assert result.returncode == 0
    assert data["valid"] is True


def test_revisionless_task_and_review_are_not_active_for_revisioned_plan(tmp_path: Path) -> None:
    root = state(tmp_path)
    (root / "tasks/task.json").write_text(json.dumps({"status": "blocked"}))
    review_data = json.loads((root / "reviews/independent.json").read_text())
    review_data.pop("plan_revision", None)
    (root / "reviews/independent.json").write_text(json.dumps(review_data))
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert "No tasks found — plan execution incomplete" in data["errors"]
    assert "Independent review cardinality must be exact: 0/1" in data["errors"]


def test_not_yet_complete_is_rejected(tmp_path: Path) -> None:
    state(tmp_path, status="NOT YET COMPLETE")
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any("not complete" in error.lower() for error in data["errors"])


def test_low_observed_level_is_rejected(tmp_path: Path) -> None:
    state(tmp_path, observed="L0")
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert "Observed green level L0 does not satisfy required L2" in data["errors"]


def test_empty_review_directory_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    for path in (root / "reviews").glob("*.json"):
        path.unlink()
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert data["checks"]["independent_reviews"] == "FAIL (0/1)"
    assert data["checks"]["review:acceptance"] == "MISSING"
    assert data["checks"]["review:quality"] == "MISSING"


def test_non_pass_and_bare_reviews_are_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    (root / "reviews/quality.json").write_text(json.dumps(review("quality", "quality", verdict="PENDING")))
    (root / "reviews/acceptance.json").write_text('{"verdict":"PASS"}')
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any("Invalid review JSON or schema" in error for error in data["errors"])


def test_missing_independent_review_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    (root / "reviews/independent.json").unlink()
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert "Independent review cardinality must be exact: 0/1" in data["errors"]


def test_duplicate_reviewer_is_rejected(tmp_path: Path) -> None:
    """Lean may share one reviewer across roles, but never with the implementer."""
    root = state(tmp_path)
    data = json.loads((root / "reviews/independent.json").read_text())
    data["reviewer"] = "local-implementer"
    data["review_id"] = "local-implementer"
    (root / "reviews/independent.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1
    assert "Required reviewer identity must differ from implementer identity and approval authority" in output["errors"]


def test_review_candidate_must_match_verification_candidate(tmp_path: Path) -> None:
    root = state(tmp_path)
    data = json.loads((root / "reviews/quality.json").read_text())
    data["candidate_fingerprint"] = "different-candidate"
    (root / "reviews/quality.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1
    assert any("candidate fingerprint" in error.lower() for error in output["errors"])


def test_invalid_json_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    (root / "tasks/bad.json").write_text("{bad")
    (root / "verification.json").write_text("{bad")
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any(error.startswith("Invalid task JSON: bad") for error in data["errors"])
    assert data["checks"]["verification"] == "INVALID"


def test_fingerprint_cli_outputs_stable_hash(tmp_path: Path) -> None:
    root = state(tmp_path)
    result = subprocess.run(
        [sys.executable, str(ENFORCER), "--fingerprint", "--candidate-root", str(tmp_path), "--state-dir", str(root)],
        text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0
    fingerprint = result.stdout.strip()
    assert len(fingerprint) == 64
    # Stable across repeated invocations on an unchanged candidate
    result2 = subprocess.run(
        [sys.executable, str(ENFORCER), "--fingerprint", "--candidate-root", str(tmp_path), "--state-dir", str(root)],
        text=True, capture_output=True, check=False,
    )
    assert result2.stdout.strip() == fingerprint


def test_packet_budget_overflow_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    data = json.loads((root / "reviews/independent.json").read_text())
    data["acceptance_criteria_count"] = 8
    data["changed_files_count"] = 16
    (root / "reviews/independent.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1
    assert any("packet exceeds 6 acceptance criteria" in e for e in output["errors"])
    assert any("packet exceeds 15 changed files" in e for e in output["errors"])


@pytest.mark.parametrize(
    "ac_count,file_count,expected",
    [
        (7, 15, "packet exceeds 6 acceptance criteria"),
        (6, 16, "packet exceeds 15 changed files"),
    ],
)
def test_packet_budget_one_over_limit_is_rejected(
    tmp_path: Path, ac_count: int, file_count: int, expected: str
) -> None:
    root = state(tmp_path)
    data = json.loads((root / "reviews/independent.json").read_text())
    data["acceptance_criteria_count"] = ac_count
    data["changed_files_count"] = file_count
    (root / "reviews/independent.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1
    assert any(expected in e for e in output["errors"])


def test_packet_budget_uses_actual_accepted_criteria_when_count_is_omitted(tmp_path: Path) -> None:
    root = state(tmp_path)
    from test_route_contract_enforcement import _accepted_plan
    limit = load_enforcer().MANIFEST["review_boundary_contract"]["max_material_criteria"]
    plan = json.loads((root / "plan.json").read_text())
    plan["acceptance_criteria"] = _accepted_plan("lean", tuple(f"AC{i}" for i in range(1, limit + 2)))["acceptance_criteria"]
    (root / "plan.json").write_text(json.dumps(plan))
    path = root / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["per_ac_verdict"] = {ac["id"]: {"status": "met", "evidence": "The source runtime output verifies this accepted invariant"}
                              for ac in plan["acceptance_criteria"]}
    path.write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1, output["errors"]
    assert output["checks"]["review_integrity"] == "FAIL"


def test_packet_budget_at_declared_limit_is_accepted(tmp_path: Path) -> None:
    root = state(tmp_path)
    from test_route_contract_enforcement import _accepted_plan
    plan = json.loads((root / "plan.json").read_text())
    plan["acceptance_criteria"] = _accepted_plan("lean", tuple(f"AC{i}" for i in range(1, 7)))["acceptance_criteria"]
    (root / "plan.json").write_text(json.dumps(plan))
    data = json.loads((root / "reviews/independent.json").read_text())
    data["per_ac_verdict"] = {ac["id"]: {"status": "met", "evidence": "The actual source runtime value satisfies this accepted invariant"}
                              for ac in plan["acceptance_criteria"]}
    data["acceptance_criteria_count"] = 6
    data["changed_files_count"] = 15
    (root / "reviews/independent.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 0
    assert output["valid"] is True


def test_live_schema2_token_accepted_and_legacy_rejected(tmp_path, monkeypatch):
    module = load_enforcer()
    monkeypatch.setenv("HERMES_WORKFLOW_GUARD_SECRET", TEST_GUARD_SECRET)
    root = state(tmp_path)
    assert module._validate_lane_event(root, "lean", tmp_path) is None
    event = json.loads((root / "lane_event.json").read_text())
    event["version"] = "1.1"
    (root / "lane_event.json").write_text(json.dumps(event))
    assert module._validate_lane_event(root, "lean", tmp_path) is not None


def test_missing_implementer_blocks_review_and_final(tmp_path):
    root = state(tmp_path)
    plan = json.loads((root / "plan.json").read_text())
    plan.pop("implementer_id", None)
    (root / "plan.json").write_text(json.dumps(plan))
    result, data = report(tmp_path)
    assert result.returncode == 1
    assert any("Implementer identity is required" in error for error in data["errors"])
    assert data["checks"]["verification"].startswith("FAIL")


def test_only_canonical_workflow_archive_is_excluded(tmp_path):
    module = load_enforcer()
    root = tmp_path / ".hermes/state"
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    original = module.compute_candidate_fingerprint(tmp_path, root)
    archived = tmp_path / ".hermes/archive/entry/evidence"
    archived.mkdir(parents=True)
    (archived / "receipt.txt").write_text("workflow evidence")
    assert module.compute_candidate_fingerprint(tmp_path, root) == original
    source_archive = tmp_path / "src/archive"
    source_archive.mkdir(parents=True)
    (source_archive / "module.py").write_text("VALUE = 2\n")
    changed = module.compute_candidate_fingerprint(tmp_path, root)
    assert changed != original
    (source_archive / "module.py").write_text("VALUE = 3\n")
    assert module.compute_candidate_fingerprint(tmp_path, root) != changed


def test_history_interface_rejects_live_state(tmp_path):
    module = load_enforcer()
    root = state(tmp_path)
    assert module._validate_archived_lane_event(root.parent, "lean", tmp_path) is not None


def test_old_archive_requires_real_receipt_and_live_stays_stale(tmp_path, monkeypatch):
    from datetime import datetime, timezone, timedelta
    import shutil
    module = load_enforcer()
    monkeypatch.setenv("HERMES_WORKFLOW_GUARD_SECRET", TEST_GUARD_SECRET)
    live = state(tmp_path)
    event = json.loads((live / "lane_event.json").read_text())
    event["recorded_at"] = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    spec = importlib.util.spec_from_file_location("history_signer", PACK / "scripts/tool-guard.py")
    assert spec and spec.loader
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    (live / "lane_event.json").write_text(json.dumps(guard._sign_lane_event(event)))
    assert module._validate_lane_event(live, "lean", tmp_path) is not None
    directory = tmp_path / ".hermes/archive/old-change"
    shutil.copytree(live, directory / "evidence")
    verification_path = directory / "evidence/verification.json"
    verification = json.loads(verification_path.read_text())
    verification.update(lane_id="historical-lane", commit="commit-1")
    verification_path.write_text(json.dumps(verification))
    from archive_ledger import evidence_digests, digest_mapping
    rows = evidence_digests(directory / "evidence")
    receipt = {"schema_version": 2, "status": "verified_archive", "route": "lean",
               "candidate_fingerprint": verification["candidate_fingerprint"],
               "lane_id": "historical-lane", "evidence_files": rows,
               "evidence_digest": digest_mapping(rows)}
    (directory / "receipt.json").write_text(json.dumps(receipt))
    args = dict(candidate_fingerprint=verification["candidate_fingerprint"], commit="commit-1")
    assert module._validate_archived_lane_event(directory, "lean", tmp_path, **args) is None
    # Canonical archive itself must not resolve to an external tree.
    canonical = tmp_path / ".hermes/archive"
    external = tmp_path / "external-archive"
    canonical.rename(external)
    canonical.symlink_to(external, target_is_directory=True)
    assert module._validate_archived_lane_event(canonical / "old-change", "lean", tmp_path, **args) is not None
    canonical.unlink()
    external.rename(canonical)
    assert module._validate_archived_lane_event(directory, "full", tmp_path, **args) is not None
    assert module._validate_archived_lane_event(directory, "lean", tmp_path, commit="wrong") is not None
    receipt.pop("lane_id")
    (directory / "receipt.json").write_text(json.dumps(receipt))
    assert module._validate_archived_lane_event(directory, "lean", tmp_path, **args) is not None


def test_ai_exit_artifact_alternatives_match_required_contract():
    module = load_enforcer()
    ai = module.ROUTES["ai_release"]
    assert set(ai["stage_artifacts"]["exit"]) == set(ai["required_artifacts"])


def test_lane_event_resolves_from_canonical_project_state_dir(tmp_path, monkeypatch):
    """A lane whose artifacts live in a separate state_dir still validates: the
    lane_event.json is the canonical project-authorization artifact, so the
    enforcer resolves it from candidate_root/.hermes/state when the state_dir
    has none of its own."""
    import shutil
    module = load_enforcer()
    monkeypatch.setenv("HERMES_WORKFLOW_GUARD_SECRET", TEST_GUARD_SECRET)
    root = state(tmp_path)  # canonical lane_event at tmp_path/.hermes/state/lane_event.json

    lane_dir = tmp_path / "elsewhere" / "task-state"
    shutil.copytree(root, lane_dir, dirs_exist_ok=True)
    (lane_dir / "lane_event.json").unlink()
    assert not (lane_dir / "lane_event.json").exists()
    # state_dir has no lane_event, but candidate_root's canonical .hermes/state does
    assert module._validate_lane_event(lane_dir, "lean", tmp_path) is None

    # a project with no canonical lane_event anywhere fails closed, never crashes
    other = tmp_path / "other-root"
    (other / ".hermes" / "state").mkdir(parents=True)
    empty = tmp_path / "nowhere"
    empty.mkdir()
    err = module._validate_lane_event(empty, "lean", other)
    assert err and "lane_event" in err.lower()

