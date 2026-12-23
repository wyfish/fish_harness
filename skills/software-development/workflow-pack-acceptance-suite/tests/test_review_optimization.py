"""Review effectiveness contracts: blocking severity, scope staleness, single packet.

These pin the optimizations that move review effort from form to substance:
- only blocking findings can fail a review (non-blocking are follow-ups);
- a review stays current while its reviewed scope is unchanged;
- lean runs one reviewer over one packet and may share the verifier script path;
- validator wording no longer rejects honest probe evidence.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_gate_enforcer as base  # noqa: E402

PACK = Path(__file__).resolve().parents[2]
ENFORCER = PACK / "workflow-shared-references/scripts/gate_enforcer.py"


def load_gate():
    return base.load_enforcer()


def patched_gate(monkeypatch):
    """Load the enforcer with lane/green/route plumbing isolated."""
    gate = load_gate()
    monkeypatch.setattr(gate, "_validate_lane_event", lambda *a, **k: None)
    monkeypatch.setattr(gate, "_route_specific_checks",
                        lambda route, state, fp, checks, errors, **kw: checks.update(tdd="PASS"))
    monkeypatch.setattr(gate, "_replay_final_green", lambda *a, **k: (True, "test isolation only"))
    return gate


def write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data))


def rebind_verification(state: Path, fingerprint: str) -> None:
    path = state / "verification.json"
    data = json.loads(path.read_text())
    data["candidate_fingerprint"] = fingerprint
    write(path, data)


def declare_scope(state: Path, gate, root: Path, files: list[str]) -> str:
    scope = gate.compute_scope_fingerprint(root, files)
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data["covered_files"] = files
        data["scope_fingerprint"] = scope
        write(path, data)
    return scope


def test_blocking_findings_reject_review(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/quality.json"
    data = json.loads(path.read_text())
    data.update({"blocking_findings": 1, "nonblocking_findings": 3})
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("Invalid review JSON" in error for error in result["errors"])


def test_nonblocking_findings_do_not_gate(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data.update({"blocking_findings": 0, "nonblocking_findings": 4})
        write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]


def test_out_of_scope_edit_keeps_review_current(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    original = gate.compute_candidate_fingerprint(tmp_path, state)
    declare_scope(state, gate, tmp_path, ["source.py"])
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/notes.md").write_text("unrelated documentation\n")
    drifted = gate.compute_candidate_fingerprint(tmp_path, state)
    assert drifted != original
    rebind_verification(state, drifted)
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]
    assert any("Scope-scoped" in warning or "scope-stable" in warning for warning in result["warnings"])


def test_in_scope_edit_restages_review(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    declare_scope(state, gate, tmp_path, ["source.py"])
    (tmp_path / "source.py").write_text("VALUE = 2\n")
    drifted = gate.compute_candidate_fingerprint(tmp_path, state)
    rebind_verification(state, drifted)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("candidate fingerprint does not match" in error for error in result["errors"])


def test_unrelated_review_without_scope_is_stale(tmp_path: Path, monkeypatch) -> None:
    """Without a declared scope, whole-tree drift still restages the review."""
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    (tmp_path / "extra.txt").write_text("drift\n")
    rebind_verification(state, gate.compute_candidate_fingerprint(tmp_path, state))
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_synthetic_probe_evidence_is_substantive(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["evidence"]["runtime"] = "probe executed with synthetic fixture rows and matched expected values"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]


def test_class_plus_placeholder_word_is_still_rejected(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["evidence"]["runtime"] = "runtime PASS"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("Invalid review JSON" in error for error in result["errors"])


def _registry_state(tmp_path: Path, gate, *, approved_by: str | None) -> Path:
    """One-boundary lean registry with a shared reviewer and derived approval."""
    state = tmp_path / ".hermes/state"
    (state / "tasks").mkdir(parents=True)
    (state / "reviews").mkdir()
    (tmp_path / "one.py").write_text("ONE = 1\n")
    (state / "spec-lite.md").write_text("# lean spec\n")
    registry = {
        "schema_version": 1, "plan_revision": "r1",
        "covered_files": ["one.py"], "material_ac_ids": ["AC1"],
        "boundaries": [{
            "boundary_id": "task-one", "review_boundary": "task", "task_ids": ["one"],
            "covered_files": ["one.py"], "material_ac_ids": ["AC1"],
        }],
    }
    plan = {"route": "lean", "implementer_id": "builder", "plan_revision": "r1",
            "review_boundaries": registry, "acceptance_criteria": [
                {"id": "AC1", "text": "Accepted ONE value remains integer 1", "source_ref": "spec-lite.md"}]}
    if approved_by is not None:
        plan["approved_by"] = approved_by
    write(state / "plan.json", plan)
    write(state / "tasks/one.json",
          {"status": "complete", "plan_revision": "r1", "review_boundary_ids": ["task-one"]})
    fingerprint = gate.compute_candidate_fingerprint(tmp_path, state)
    from test_route_contract_enforcement import _execution_record
    compile_ref = _execution_record(state, fingerprint, "compile", [
        sys.executable, "-c",
        "from pathlib import Path; compile(Path('one.py').read_text(), 'one.py', 'exec'); print('Compiled one.py successfully')"])
    runtime_ref = _execution_record(state, fingerprint, "runtime", [
        sys.executable, "-c",
        "import runpy; assert runpy.run_path('one.py')['ONE'] == 1; print('Runtime assertion on one.py passed')"])
    (state / "evidence").mkdir(exist_ok=True)
    (state / "evidence/output.txt").write_text("automated checks completed successfully\n")
    write(state / "evidence/checks.json", {
        "exit_code": 0, "candidate_fingerprint": fingerprint,
        "output": "Automated focused checks completed successfully"})
    evidence = {
        "independent": {
            "grep": "AC1 -> one.py:1", "compile": "python compile accepted one.py",
            "logic": "single assignment boundary verified", "runtime": "runpy assertion returned ONE == 1",
        },
        "acceptance": {
            "acceptance_matrix": "AC1 satisfied by current independent evidence",
            "independent_evidence_refs": ["packet-review"],
            "gap_checks": "no missing or conflicting evidence remains",
        },
        "quality": {
            "automated_checks_ref": "evidence/checks.json",
            "manual_findings": "simplicity and coupling reviewed incrementally",
            "risk_findings": "no security or dependency risk remains",
        },
    }
    for role in ("independent", "acceptance", "quality"):
        review = {
            "boundary_id": "task-one", "review_boundary": "task", "task_ids": ["one"],
            "covered_files": ["one.py"], "material_ac_ids": ["AC1"],
            "review_id": "packet-review", "review_type": role, "status": "active",
            "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
            "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"],
            "verdict": "PASS", "reviewer_id": "reviewer-a", "blocking_findings": 0,
            "primary_scope": "one.py implementation", "candidate_fingerprint": fingerprint,
            "evidence": evidence[role], "plan_revision": "r1",
        }
        if role == "independent":
            review["execution_refs"] = {"compile": compile_ref, "runtime": runtime_ref}
        # One review_id would collide; keep distinct ids but one reviewer identity.
        review["review_id"] = f"packet-{role}"
        evidence[role] = dict(evidence[role])
        if role == "acceptance":
            review["evidence"]["independent_evidence_refs"] = ["packet-independent"]
        write(state / f"reviews/{role}.json", review)
    write(state / "verification.json", {
        "status": "COMPLETE", "verdict": "SATISFIED", "required_level": "L2",
        "observed_level": "L2", "candidate_fingerprint": fingerprint,
        "verifier_id": "final-verifier", "verification_mode": "parent-script",
        "review_boundary_ids": ["task-one"],
    })
    return state


def test_lean_single_packet_shared_reviewer_with_derived_approval(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = _registry_state(tmp_path, gate, approved_by="user-authority")
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]
    assert result["checks"]["review_registry_approval"] == "DERIVED"


def test_derived_approval_cannot_be_self_signed(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = _registry_state(tmp_path, gate, approved_by="builder")
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("approved_by" in error for error in result["errors"])


def test_registry_without_any_approval_authority_fails(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = _registry_state(tmp_path, gate, approved_by=None)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("approved_by" in error for error in result["errors"])


def test_full_rejects_parent_script_verification(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "verification.json"
    data = json.loads(path.read_text())
    data["verification_mode"] = "parent-script"
    write(path, data)
    result = gate.check_gates("full", state, tmp_path)
    assert any("verification_mode" in error for error in result["errors"])


def test_hotfix_deploy_level_requires_l4_or_deferral(tmp_path: Path) -> None:
    gate = load_gate()
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    write(state / "plan.json", {})
    fingerprint = "f" * 64
    checks: dict = {}
    errors: list = []
    gate._route_specific_checks("hotfix", state, fingerprint, checks, errors)
    assert checks["deploy_level"] == "FAIL"
    write(state / "deployment.json", {
        "status": "DEPLOYED", "candidate_fingerprint": fingerprint,
        "deployment_ref": "ref", "rollback_ref": "rollback",
        "l4_deferred": True, "execution_ref": "automated/test-evidence.json"})
    checks = {}
    errors = []
    gate._route_specific_checks("hotfix", state, fingerprint, checks, errors)
    assert checks["deploy_level"] == "PASS"


def test_scope_fingerprint_cli_is_scope_narrow(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("A = 1\n")
    (tmp_path / "b.py").write_text("B = 1\n")
    command = [sys.executable, str(ENFORCER), "--fingerprint", "--scope-files", "a.py",
               "--candidate-root", str(tmp_path), "--state-dir", str(tmp_path / ".hermes/state")]
    first = subprocess.run(command, text=True, capture_output=True, check=True).stdout.strip()
    assert len(first) == 64
    (tmp_path / "b.py").write_text("B = 2\n")
    assert subprocess.run(command, text=True, capture_output=True, check=True).stdout.strip() == first
    (tmp_path / "a.py").write_text("A = 2\n")
    assert subprocess.run(command, text=True, capture_output=True, check=True).stdout.strip() != first


def test_contract_declares_review_effectiveness_policies() -> None:
    canon = json.loads((PACK / "workflow-shared-references/references/route-contracts.json").read_text())
    assert canon["review_finding_policy"]["blocking_classes"]
    assert canon["staleness_policy"]["mode"] == "scope_scoped"
    assert canon["staleness_policy"]["whole_tree_required_at"] == "final-verification"
    assert canon["routes"]["lean"]["reviewer_identity_rule"] == "implementer_distinct"
    assert canon["routes"]["full"]["reviewer_identity_rule"] == "independent_distinct"
    assert canon["routes"]["hotfix"]["verification_level"] == "L2"
    assert canon["routes"]["hotfix"]["deploy_verification_level"] == "L4"


def test_scope_with_nonexistent_file_cannot_stay_stable(tmp_path: Path, monkeypatch) -> None:
    """A typo or deleted path must not become a permanently stable scope."""
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    scope = declare_scope(state, gate, tmp_path, ["source.py"])
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data["covered_files"] = ["ghost.py"]
        data["scope_fingerprint"] = scope
        write(path, data)
    (tmp_path / "source.py").write_text("VALUE = 99\n")
    rebind_verification(state, gate.compute_candidate_fingerprint(tmp_path, state))
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("candidate fingerprint does not match" in error for error in result["errors"])


def test_scope_smaller_than_declared_change_size_is_rejected(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    declare_scope(state, gate, tmp_path, ["source.py"])
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["changed_files_count"] = 3
    write(path, data)
    (tmp_path / "extra.txt").write_text("drift\n")
    rebind_verification(state, gate.compute_candidate_fingerprint(tmp_path, state))
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_boundary_packet_scope_is_root_bound_not_cwd_bound(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = _registry_state(tmp_path, gate, approved_by="user-authority")
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data["scope_fingerprint"] = gate.compute_scope_fingerprint(tmp_path, ["one.py"])
        write(path, data)
    (tmp_path / "outside.txt").write_text("unrelated\n")
    rebind_verification(state, gate.compute_candidate_fingerprint(tmp_path, state))
    monkeypatch.chdir(tmp_path.parent)
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]


def test_class_word_inside_a_real_result_is_accepted(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["evidence"]["compile"] = "compile ok (py_compile exit 0 on 3 changed files)"
    data["evidence"]["runtime"] = "compile n/a - no build step in this diff, runtime probe below"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]


def test_bare_class_plus_soft_word_is_still_rejected(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["evidence"]["compile"] = "compile ok"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_blocking_findings_must_be_declared_on_graded_routes(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/quality.json"
    data = json.loads(path.read_text())
    data.pop("blocking_findings")
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("Invalid review JSON" in error for error in result["errors"])


def test_nonblocking_findings_type_is_checked(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/quality.json"
    data = json.loads(path.read_text())
    data["nonblocking_findings"] = "many"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_parent_script_mode_is_rejected_outside_the_allowed_routes(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "verification.json"
    data = json.loads(path.read_text())
    data["verification_mode"] = "parent-script"
    write(path, data)
    hotfix_result = gate.check_gates("hotfix", state, tmp_path)
    assert any("verification_mode" in error for error in hotfix_result["errors"])


def test_stamp_review_fills_both_fingerprints(tmp_path: Path) -> None:
    """Reviewers declare covered_files; the gate stamps the hashes from the tree."""
    state = base.state(tmp_path)
    path = state / "reviews/stamped.json"
    write(path, {
        "review_id": "stamped", "review_type": "independent", "status": "active",
        "verdict": "PASS", "reviewer_id": "reviewer-b",
        "primary_scope": "changed component implementation",
        "covered_files": ["source.py"],
        "blocking_findings": 0,
        "per_ac_verdict": {"AC1": {"status": "met", "evidence": "probe printed 42 matching the criterion"}},
        "residual_risks": ["Retry path outside the reviewed scope is unchanged"],
        "evidence": {
            "grep": "source.py:3 assigns the value the criterion names",
            "logic": "single assignment, no branching, no shared state",
            "runtime": "probe printed 42 which matches the acceptance value",
        },
    })
    run = subprocess.run([sys.executable, str(ENFORCER), "--stamp-review", str(path),
                          "--candidate-root", str(tmp_path), "--state-dir", str(state)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    stamped = json.loads(path.read_text())
    assert len(stamped["candidate_fingerprint"]) == 64
    assert len(stamped["scope_fingerprint"]) == 64
    ok, note = base.load_enforcer()._review_candidate_ok(stamped, tmp_path, stamped["candidate_fingerprint"])
    assert ok and note == "exact"


def test_compile_evidence_follows_the_change_surface() -> None:
    """A docs-only scope needs no compile row; a source scope does."""
    gate = base.load_enforcer()
    review = {
        "review_type": "independent", "verdict": "PASS", "reviewer_id": "reviewer-a",
        "candidate_fingerprint": "a" * 64, "primary_scope": "docs update for the export column rule",
        "covered_files": ["README.md"], "blocking_findings": 0,
        "per_ac_verdict": {"AC1": {"status": "met", "evidence": "README line 12 states the rule"}},
        "residual_risks": ["No runtime code touched, so no behavioural risk remains"],
        "evidence": {
            "grep": "README.md:12 states the chosen column order rule",
            "logic": "documentation only, no executable path changed",
            "runtime": "probe re-ran the export path and printed three selected columns",
        },
    }
    assert gate._review_valid(review, require_grading=True)
    review["covered_files"] = ["source.py"]
    assert not gate._review_valid(review, require_grading=True)


def test_per_ac_verdict_not_met_blocks_pass(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["per_ac_verdict"]["AC1"]["status"] = "not_met"
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_per_ac_verdict_unknown_blocks_pass(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["per_ac_verdict"]["AC1"]["status"] = "unknown"
    write(path, data)
    assert not gate.check_gates("lean", state, tmp_path)["valid"]


def test_missing_business_verdict_fields_block_pass(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    for field in ("per_ac_verdict", "residual_risks"):
        state = base.state(tmp_path / field)
        path = state / "reviews/independent.json"
        data = json.loads(path.read_text())
        data.pop(field)
        write(path, data)
        assert not gate.check_gates("lean", state, tmp_path / field)["valid"], field


def test_residual_risks_must_be_concrete(tmp_path: Path, monkeypatch) -> None:
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["residual_risks"] = ["ok"]
    write(path, data)
    assert not gate.check_gates("lean", state, tmp_path)["valid"]


def retarget_evidence(state: Path, fingerprint: str) -> None:
    """Rebind fixture execution records to a new candidate fingerprint."""
    for path in state.rglob("*.json"):
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(data, dict) and "candidate_fingerprint" in data:
            data["candidate_fingerprint"] = fingerprint
            path.write_text(json.dumps(data))


def _docs_only_state(tmp_path: Path, gate) -> tuple[Path, Path]:
    state = base.state(tmp_path)
    (tmp_path / "README.md").write_text("docs only\n")
    fp = gate.compute_candidate_fingerprint(tmp_path, state)
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data["candidate_fingerprint"] = fp
        if name == "independent":
            data["covered_files"] = ["README.md"]
            data["evidence"].pop("compile", None)
            data.get("execution_refs", {}).pop("compile", None)
        write(path, data)
    retarget_evidence(state, fp)
    return state, tmp_path


def test_docs_only_review_passes_the_real_gate(tmp_path: Path, monkeypatch) -> None:
    """B1: the exemption must hold through check_gates, not only the schema check."""
    gate = patched_gate(monkeypatch)
    state, root = _docs_only_state(tmp_path, gate)
    rebind_verification(state, gate.compute_candidate_fingerprint(root, state))
    result = gate.check_gates("lean", state, root)
    assert result["valid"], result["errors"]


def test_source_change_declared_as_docs_still_needs_compile(tmp_path: Path, monkeypatch) -> None:
    """B2: the exemption is checked against the real diff, not the declared scope."""
    gate = patched_gate(monkeypatch)
    state = base.state(tmp_path)
    (tmp_path / "README.md").write_text("docs\n")
    (tmp_path / "source.py").write_text("VALUE = 2\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.py", "README.md"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=f", "-c", "user.email=f@x.invalid",
                    "commit", "-qm", "baseline"], check=True)
    (tmp_path / "source.py").write_text("VALUE = 3\n")
    fp = gate.compute_candidate_fingerprint(tmp_path, state)
    for name in ("independent", "acceptance", "quality"):
        path = state / "reviews" / f"{name}.json"
        data = json.loads(path.read_text())
        data["candidate_fingerprint"] = fp
        if name == "independent":
            data["covered_files"] = ["README.md"]
            data["evidence"].pop("compile", None)
        write(path, data)
    retarget_evidence(state, fp)
    rebind_verification(state, fp)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    # The review either fails schema validation for the missing compile row or fails the
    # explicit execution-ref check; both are the compile requirement doing its job.
    assert any(
        "compile" in error or "Invalid review JSON" in error for error in result["errors"]
    ), result["errors"]


def test_ac_verdict_keys_must_match_declared_criteria(tmp_path: Path, monkeypatch) -> None:
    """B3: judging an invented AC id does not satisfy the material criteria."""
    gate = patched_gate(monkeypatch)
    state = _registry_state(tmp_path, gate, approved_by="user-authority")
    path = state / "reviews/independent.json"
    data = json.loads(path.read_text())
    data["per_ac_verdict"] = {"AC-IMAGINARY-9": {"status": "met", "evidence": "probe output for a criterion nobody asked for"}}
    write(path, data)
    result = gate.check_gates("lean", state, tmp_path)
    assert not result["valid"]


def test_explicit_none_residual_risk_is_accepted(tmp_path: Path, monkeypatch) -> None:
    """B4: the shipped 'write none' instruction must actually pass."""
    gate = patched_gate(monkeypatch)
    for value in ("none", ["none"]):
        state = base.state(tmp_path / str(len(str(value))))
        path = state / "reviews/independent.json"
        data = json.loads(path.read_text())
        data["residual_risks"] = value
        write(path, data)
        result = gate.check_gates("lean", state, tmp_path / str(len(str(value))))
        assert result["valid"], result["errors"]


def test_full_route_may_merge_acceptance_and_quality_identity() -> None:
    """Business verdicts, not extra identities: full keeps two independent reviewers
    with distinct identities and scopes, but one of them may also issue the
    acceptance and quality verdicts. Independent reviewers still may not share an
    identity, and the implementer is excluded separately."""
    canon = json.loads((PACK / "workflow-shared-references/references/route-contracts.json").read_text())
    assert canon["routes"]["full"]["reviewer_identity_rule"] == "independent_distinct"
    assert canon["routes"]["lean"]["reviewer_identity_rule"] == "implementer_distinct"
    gate = load_gate()
    # two independent reviewers, acceptance/quality reusing one of them -> allowed
    assert gate.identity_rule_errors("independent_distinct", ["r1", "r1", "r2"], ["r1", "r2"]) == []
    # the two independent reviews may not collapse onto one identity
    assert gate.identity_rule_errors("independent_distinct", ["r1", "r2"], ["r1", "r1"])
    # stricter routes (hotfix/ai_release style) keep one identity per role
    assert gate.identity_rule_errors("all_distinct", ["r1", "r1", "r2"], ["r1", "r2"])
