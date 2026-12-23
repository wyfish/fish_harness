"""Regressions for complementary review roles and single-evaluation verification."""
from __future__ import annotations

import importlib.util
import hashlib
import hmac
import json
import os
import re
import sys
import subprocess
from pathlib import Path
from types import ModuleType

from green_fixture_helpers import candidate_command, capture_evidence, configure_scope


PACK = Path(__file__).resolve().parents[2]
ENFORCER = PACK / "workflow-shared-references/scripts/gate_enforcer.py"
TEST_GUARD_SECRET = "audit-responsibility-test-secret"
VALIDATOR = PACK / "final-verification/scripts/green_contract_validator.py"
TEMPLATE_CHECKER = PACK / "workflow-shared-references/scripts/check_templates.py"
AUDIT_RUNNER = PACK / "scripts/run-pack-audit.sh"
AUDIT_PROTOCOLS = [
    PACK / "workflow-pack-acceptance-suite/SKILL.md",
    PACK / "workflow-pack-acceptance-suite/references/post-change-verification-checklist.md",
    PACK / "workflow-pack-acceptance-suite/references/comprehensive-final-audit-protocol.md",
    PACK / "workflow-pack-acceptance-suite/references/full-audit-execution-flow.md",
    PACK / "workflow-pack-acceptance-suite/references/last-known-acceptance-status.md",
    PACK / "workflow-pack-acceptance-suite/references/track-d-live-validation-recipe.md",
    PACK / "INSTALL.md",
    PACK / "INSTALL.zh-CN.md",
]
CI_AUDIT_SURFACES = [
    PACK / ".github/workflows/software-skill-pack-audit.yml",
    PACK / "ci-cd-integration/templates/software-skill-pack-audit.yml",
    PACK / "ci-cd-integration/templates/pack-ci-workflow.md",
]
RUNNER_DESCRIPTION_SURFACES = [
    PACK / "workflow-shared-references/SKILL.md",
    PACK / "docs/ci-audit-workflow.md",
]
CURRENT_STATUS_DOCS = [
    PACK / "claw-inspired-operator/references/troubleshooting-guide.md",
    PACK / "profile-skill-sync/SKILL.md",
    PACK / "project-bootstrap/references/pack-architecture-overview.md",
    PACK / "workflow-pack-acceptance-suite/SKILL.md",
    PACK / "workflow-pack-acceptance-suite/references/full-audit-execution-flow.md",
    PACK / "workflow-pack-acceptance-suite/references/post-change-verification-checklist.md",
    PACK / "workflow-pack-acceptance-suite/references/root-doc-audit-checklist.md",
    PACK / "workflow-pack-acceptance-suite/references/stale-reference-detection.md",
    PACK / "workflow-pack-acceptance-suite/references/version-bump-runbook.md",
    PACK / "workflow-pack-acceptance-suite/templates/acceptance-evaluator-checklist.md",
    PACK / "workflow-pack-acceptance-suite/templates/acceptance-run-report.md",
]


def _load(path: Path, name: str) -> ModuleType:
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _independent(review_id: str, reviewer: str, fingerprint: str, scope: str) -> dict:
    return {
        "review_id": review_id,
        "reviewer_id": reviewer,
        "review_type": "independent",
        "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
        "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"],
        "blocking_findings": 0,
        "primary_scope": scope,
        "verdict": "PASS",
        "candidate_fingerprint": fingerprint,
        "evidence": {
            "grep": "AC-1 maps to source.py:1 with exact implementation location",
            "compile": "python source compilation completed without errors",
            "logic": "boundary invariant and failure propagation were analyzed",
            "runtime": "focused runtime probe returned the expected observable result",
        },
    }


def _acceptance(fingerprint: str, refs: list[str]) -> dict:
    return {
        "review_id": "acceptance-current",
        "reviewer_id": "acceptance-agent",
        "review_type": "acceptance",
        "verdict": "PASS",
        "blocking_findings": 0,
        "candidate_fingerprint": fingerprint,
        "evidence": {
            "acceptance_matrix": "AC-1 is satisfied by the referenced independent evidence",
            "independent_evidence_refs": refs,
            "gap_checks": "No uncovered criterion or contradictory evidence remains",
        },
    }


def _quality(fingerprint: str) -> dict:
    return {
        "review_id": "quality-current",
        "reviewer_id": "quality-agent",
        "review_type": "quality",
        "blocking_findings": 0,
        "verdict": "PASS",
        "candidate_fingerprint": fingerprint,
        "evidence": {
            "automated_checks_ref": "automated/test-evidence.json",
            "manual_findings": "Simplicity coupling consistency and maintainability were reviewed",
            "risk_findings": "No unresolved dependency secret security or edge-case risk remains",
        },
    }


def _lane_event(route: str, project_root: Path) -> dict:
    from test_route_contract_enforcement import _lane_event as issue
    return issue(route, project_root, secret=TEST_GUARD_SECRET)


def _state(tmp_path: Path, *, full: bool = False) -> tuple[ModuleType, Path, str]:
    os.environ["HERMES_WORKFLOW_GUARD_SECRET"] = TEST_GUARD_SECRET
    enforcer = _load(ENFORCER, "gate_enforcer_optimization_test")
    state = tmp_path / ".hermes/state"
    (state / "tasks").mkdir(parents=True)
    (state / "reviews").mkdir()
    (state / ("spec.md" if full else "spec-lite.md")).write_text("approved acceptance\n")
    from test_route_contract_enforcement import _accepted_plan
    (state / "plan.json").write_text(json.dumps(_accepted_plan("full" if full else "lean", implementer_id="implementer")))
    (state / "lane_event.json").write_text(json.dumps(_lane_event("full" if full else "lean", tmp_path)))
    (state / "tasks/task.json").write_text('{"id":"task", "status":"complete", "plan_revision":"fixture-r1"}')
    if full:
        (state / "tdd.json").write_text(json.dumps({"status": "SKIPPED", "waiver": {
            "reason": "Contract fixture exercises existing implementation, not production development", "approved_by": "fixture contract"}}))
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    # Materialize the shared candidate test source before binding any review or execution.
    (state / "verification.json").write_text("{}")
    from test_route_contract_enforcement import _green_evidence
    _green_evidence(tmp_path, state, lane_id="audit-responsibility-full" if full else "audit-responsibility-lean")
    fingerprint = enforcer.compute_candidate_fingerprint(tmp_path, state)
    from test_route_contract_enforcement import _execution_record
    compile_ref = _execution_record(state, fingerprint, "compile", [sys.executable, "-c", "from pathlib import Path; compile(Path('source.py').read_text(), 'source.py', 'exec'); print('Source compilation completed without syntax errors')"])
    runtime_ref = _execution_record(state, fingerprint, "test-evidence", [sys.executable, "-c", "import runpy; assert runpy.run_path('source.py')['VALUE'] == 1; print('Runtime source value assertion completed successfully')"])
    independent = [
        _independent("ind-a", "reviewer-a", fingerprint, "component-a behavior and runtime boundaries"),
        *([_independent("ind-b", "reviewer-b", fingerprint, "component-b contract and integration risks")] if full else []),
    ]
    for review in [*independent, _acceptance(fingerprint, [item["review_id"] for item in independent]), _quality(fingerprint)]:
        review["plan_revision"] = "fixture-r1"
        if review["review_type"] == "independent":
            review["execution_refs"] = {"compile": compile_ref, "runtime": runtime_ref}
        (state / f'reviews/{review["review_id"]}.json').write_text(json.dumps(review))
    verification = json.loads((state / "verification.json").read_text())
    verification.update({
        "status": "COMPLETE", "verdict": "SATISFIED",
        "required_level": "L3" if full else "L2", "observed_level": "L3" if full else "L2",
        "candidate_fingerprint": fingerprint, "verifier_id": "verifier-agent",
    })
    (state / "verification.json").write_text(json.dumps(verification))
    return enforcer, state, fingerprint


def test_roles_use_complementary_evidence_schemas(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    result = enforcer.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]
    acceptance = json.loads((state / "reviews/acceptance-current.json").read_text())
    quality = json.loads((state / "reviews/quality-current.json").read_text())
    assert not {"grep", "compile", "logic", "runtime"} & acceptance["evidence"].keys()
    assert not {"grep", "compile", "logic", "runtime"} & quality["evidence"].keys()


def test_full_roles_use_real_l3_green_evidence(tmp_path: Path) -> None:
    enforcer, state, fingerprint = _state(tmp_path, full=True)
    result = enforcer.check_gates("full", state, tmp_path)
    assert result["valid"], result["errors"]
    verification = json.loads((state / "verification.json").read_text())
    assert verification["candidate_fingerprint"] == fingerprint
    assert verification["required_level"] == verification["observed_level"] == "L3"
    inputs = verification["green_contract_inputs"]
    assert inputs["candidate_root"] == str(tmp_path)
    assert inputs["state_dir"] == str(state)
    assert inputs["lane_id"] == verification["lane_id"] == "audit-responsibility-full"
    refs = [inputs["test_output_path"], *inputs["workspace_evidence"], inputs["regression_baseline"]]
    assert len(refs) == len(set(refs)) == 4
    current = json.loads((state / inputs["test_output_path"]).read_text())
    baseline = json.loads((state / inputs["regression_baseline"]).read_text())
    assert baseline["execution_id"] != current["execution_id"]
    assert baseline["completed_at"] <= current["started_at"]
    scope = json.loads((state / "plan.json").read_text())["verification_scope"]
    assert scope["packages"][0]["command"] == scope["workspace"]["command"] == current["command"]
    assert "discover" in current["command"]
    for ref in refs:
        evidence = json.loads((state / ref).read_text())
        assert evidence["candidate_fingerprint"] == fingerprint
        assert evidence["cwd"] == str(tmp_path) and evidence["state_dir"] == str(state)
        assert evidence["exit_code"] == evidence["tests_failed"] == 0
        assert evidence["tests_passed"] == evidence["tests_total"] == 3


def test_acceptance_rejects_missing_independent_reference(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    acceptance = json.loads((state / "reviews/acceptance-current.json").read_text())
    acceptance["evidence"]["independent_evidence_refs"] = ["missing-review"]
    (state / "reviews/acceptance-current.json").write_text(json.dumps(acceptance))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("independent evidence reference" in error.lower() for error in result["errors"])


def test_acceptance_rejects_extra_dangling_independent_reference(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    acceptance = json.loads((state / "reviews/acceptance-current.json").read_text())
    acceptance["evidence"]["independent_evidence_refs"].append("does-not-exist")
    (state / "reviews/acceptance-current.json").write_text(json.dumps(acceptance))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("independent evidence reference" in error.lower() for error in result["errors"])


def test_acceptance_rejects_duplicate_independent_reference(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    acceptance = json.loads((state / "reviews/acceptance-current.json").read_text())
    acceptance["evidence"]["independent_evidence_refs"] = ["ind-a", "ind-a"]
    (state / "reviews/acceptance-current.json").write_text(json.dumps(acceptance))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("independent evidence reference" in error.lower() for error in result["errors"])


def test_duplicate_active_review_id_is_rejected(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path, full=True)
    second = json.loads((state / "reviews/ind-b.json").read_text())
    second["review_id"] = "ind-a"
    (state / "reviews/ind-b.json").write_text(json.dumps(second))
    result = enforcer.check_gates("full", state, tmp_path)
    assert not result["valid"]
    assert any("review_id" in error.lower() for error in result["errors"])


def test_quality_rejects_missing_or_wrong_candidate_automated_reference(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    quality = json.loads((state / "reviews/quality-current.json").read_text())
    quality["evidence"]["automated_checks_ref"] = "automated/missing.json"
    (state / "reviews/quality-current.json").write_text(json.dumps(quality))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("automated evidence reference" in error.lower() for error in result["errors"])

    quality["evidence"]["automated_checks_ref"] = "automated/test-evidence.json"
    (state / "reviews/quality-current.json").write_text(json.dumps(quality))
    evidence = json.loads((state / "automated/test-evidence.json").read_text())
    evidence["candidate_fingerprint"] = "wrong-candidate"
    (state / "automated/test-evidence.json").write_text(json.dumps(evidence))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("automated evidence reference" in error.lower() for error in result["errors"])


def test_full_requires_distinct_primary_scopes(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path, full=True)
    second = json.loads((state / "reviews/ind-b.json").read_text())
    first = json.loads((state / "reviews/ind-a.json").read_text())
    second["primary_scope"] = first["primary_scope"]
    (state / "reviews/ind-b.json").write_text(json.dumps(second))
    result = enforcer.check_gates("full", state, tmp_path)
    assert not result["valid"]
    assert any("primary scopes" in error.lower() for error in result["errors"])


def test_casefolded_reviewer_identity_cannot_bypass_independence(tmp_path: Path) -> None:
    """Full keeps all-distinct roles; case/space variants cannot smuggle a duplicate."""
    enforcer, state, _ = _state(tmp_path, full=True)
    independent = json.loads((state / "reviews/ind-b.json").read_text())
    independent["reviewer_id"] = " REVIEWER-A "
    (state / "reviews/ind-b.json").write_text(json.dumps(independent))
    result = enforcer.check_gates("full", state, tmp_path)
    assert not result["valid"]
    assert any("distinct" in error.lower() for error in result["errors"])


def test_unicode_and_internal_whitespace_identity_variants_are_normalized(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path, full=True)
    independent = json.loads((state / "reviews/ind-a.json").read_text())
    other = json.loads((state / "reviews/ind-b.json").read_text())
    independent["reviewer_id"] = "Revíewer   A"
    other["reviewer_id"] = "Revi\u0301ewer A"
    (state / "reviews/ind-a.json").write_text(json.dumps(independent))
    (state / "reviews/ind-b.json").write_text(json.dumps(other))
    result = enforcer.check_gates("full", state, tmp_path)
    assert not result["valid"]
    assert any("distinct" in error.lower() for error in result["errors"])


def test_superseded_review_does_not_poison_current_gate(tmp_path: Path) -> None:
    enforcer, state, fingerprint = _state(tmp_path)
    old = _quality(fingerprint)
    old.update({"review_id": "quality-old", "reviewer_id": "reviewer-a", "status": "superseded"})
    (state / "reviews/quality-old.json").write_text(json.dumps(old))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert result["valid"], result["errors"]


def test_extra_active_review_is_ambiguous_and_blocks(tmp_path: Path) -> None:
    enforcer, state, fingerprint = _state(tmp_path)
    extra = _quality(fingerprint)
    extra.update({"review_id": "quality-extra", "reviewer_id": "quality-extra-agent", "plan_revision": "fixture-r1"})
    (state / "reviews/quality-extra.json").write_text(json.dumps(extra))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("cardinality" in error.lower() for error in result["errors"])


def test_declared_implementer_cannot_be_required_reviewer_or_verifier(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    independent = json.loads((state / "reviews/ind-a.json").read_text())
    independent["reviewer_id"] = "IMPLEMENTER"
    (state / "reviews/ind-a.json").write_text(json.dumps(independent))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("implementer" in error.lower() for error in result["errors"])


def test_declared_implementer_cannot_be_final_verifier(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    verification = json.loads((state / "verification.json").read_text())
    verification["verifier_id"] = " IMPLEMENTER "
    (state / "verification.json").write_text(json.dumps(verification))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("final verifier" in error.lower() for error in result["errors"])


def test_declared_implementer_requires_verifier_identity(tmp_path: Path) -> None:
    enforcer, state, _ = _state(tmp_path)
    verification = json.loads((state / "verification.json").read_text())
    verification.pop("verifier_id")
    (state / "verification.json").write_text(json.dumps(verification))
    result = enforcer.check_gates("lean", state, tmp_path)
    assert not result["valid"]
    assert any("verifier identity" in error.lower() for error in result["errors"])


def test_green_contract_checks_run_once_and_l3_does_not_fetch(tmp_path: Path, monkeypatch) -> None:
    validator = _load(VALIDATOR, "green_contract_single_eval_test")
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    script = "\n".join([
        "import unittest",
        "from source import VALUE",
        "class ValueTests(unittest.TestCase):",
        *[f"    def test_value_{i}(self):\n        self.assertEqual(VALUE, 1)" for i in range(10)],
        "    def test_replay_marker(self):",
        "        from pathlib import Path",
        "        marker = Path('.hermes/state') / (__name__ + '.runs')",
        "        marker.write_text(marker.read_text() + 'run\\n' if marker.exists() else 'run\\n')",
        "",
    ])
    paths = [state / name for name in ("test.json", "workspace-a.json", "workspace-b.json")]
    modules = [f"test_workspace_{index}" for index in range(len(paths))]
    for module in modules:
        candidate_command(tmp_path, source=script, module=module)
    full_command = [sys.executable, "-B", "-m", "unittest", "discover", "-v"]
    configure_scope(tmp_path, state, full_command)
    baseline = state / "baseline.json"
    capture_evidence(baseline, tmp_path, full_command, state)
    for path in paths:
        capture_evidence(path, tmp_path, full_command, state)
    for module in modules:
        (state / (module + '.runs')).unlink()
    real_run = subprocess.run
    calls = []
    def tracked_run(argv, **kwargs):
        calls.append(tuple(argv))
        return real_run(argv, **kwargs)
    monkeypatch.setattr(validator.subprocess, "run", tracked_run)
    for invocation in (1, 2):
        result = validator.evaluate_contract("L3", paths[0], paths[1:], "main", None,
                                             regression_baseline=baseline, candidate_root=tmp_path,
                                             state_dir=state)
        assert result["verdict"] == "SATISFIED", result
        for module in modules:
            # Collection imports modules but never executes these test bodies.
            marker = state / (module + '.runs')
            assert marker.read_text().splitlines() == ['run'] * invocation
    assert not any(call[:2] == ("git", "fetch") for call in calls)


def test_acceptance_quality_template_does_not_inherit_independent_only_scope() -> None:
    checker = _load(TEMPLATE_CHECKER, "template_checker_role_boundary_test")
    result = checker.check_skill_templates(PACK / "dual-review")
    assert result["status"] in ("ok", "no_fields"), result.get("mismatches", result.get("status"))
    assert "primary_scope" not in result["fields_in_skill"]


def test_pack_audit_runner_invokes_each_local_check_once_and_includes_tests() -> None:
    content = AUDIT_RUNNER.read_text()
    commands = {
        "commercial-hardening-audit.py": 1,
        "internal-integrity-audit.py": 1,
        "check_references.py\" --self-test": 1,
        "check_references.py\"": 2,
        "check_templates.py": 1,
        '"$PYTHON" -m pytest -q': 1,
    }
    for token, expected in commands.items():
        assert len(re.findall(re.escape(token), content)) == expected, token


def test_maintained_audit_protocols_use_runner_without_repeating_constituents() -> None:
    repeated = (
        "python3 -m pytest -q",
        "python3 workflow-pack-acceptance-suite/scripts/commercial-hardening-audit.py",
        "python3 workflow-pack-acceptance-suite/scripts/internal-integrity-audit.py",
        "python3 workflow-shared-references/scripts/check_references.py",
        "python3 workflow-shared-references/scripts/check_templates.py",
    )
    # The owner names the runner; individual guides may reference that owner
    # without repeating a literal command or the constituent control inventory.
    assert "scripts/run-pack-audit.sh" in AUDIT_PROTOCOLS[0].read_text()
    for path in AUDIT_PROTOCOLS:
        content = path.read_text()
        commands = [line.strip() for line in content.splitlines()
                    if not line.lstrip().startswith('#')]
        assert not any(line.startswith(command) for line in commands for command in repeated), path


def test_ci_surfaces_do_not_repeat_controls_owned_by_pack_audit_runner() -> None:
    repeated = (
        "python -m pytest -q",
        "python3 -m pytest -q",
        "python workflow-shared-references/scripts/check_references.py",
        "python workflow-shared-references/scripts/check_templates.py",
        "python3 workflow-shared-references/scripts/check_references.py",
        "python3 workflow-shared-references/scripts/check_templates.py",
    )
    for path in CI_AUDIT_SURFACES:
        content = path.read_text()
        assert "run-pack-audit.sh" in content, path
        assert not any(command in content for command in repeated), path


def test_runner_descriptions_name_the_complete_owned_control_set() -> None:
    required = ("structural", "internal integrity", "reference", "template", "pytest")
    for path in RUNNER_DESCRIPTION_SURFACES:
        content = path.read_text().lower()
        assert all(term in content for term in required), path


def test_executable_ci_template_matches_canonical_distinct_controls() -> None:
    canonical_path = PACK / ".github/workflows/software-skill-pack-audit.yml"
    template_path = PACK / "ci-cd-integration/templates/software-skill-pack-audit.yml"
    canonical_text = canonical_path.read_text()
    template_text = template_path.read_text()
    required = ("run-pack-audit.sh", "compileall", "Legal release surface")
    for term in required:
        assert term in canonical_text
        assert term in template_text

    import yaml

    for path in (canonical_path, template_path):
        workflow = yaml.safe_load(path.read_text())
        commands = "\n".join(str(step.get("run", "")) for step in workflow["jobs"]["audit"]["steps"])
        assert "sync-external-docs.py --check" not in commands


def test_current_status_docs_do_not_preserve_unreproducible_inventory_counts() -> None:
    stale = (
        "56 sub-tests",
        "38 sub-skills + 1 entry",
        "39 (38 sub-skills + 1 root entry)",
        "should be 39",
        "should be 15",
        "40 sub-skills",
        "41st skill",
        "= 40 (39 sub-skills + 1 root entry)",
        "23+ SKILL.md",
        "all 11 reference files",
        "Pack Architecture (34 skills)",
        "expect 40",
        "all 39 rows",
        '"40 skills" when pack has 41',
        "Overall Behavioral: <pass>/40",
        "Overall Behavioral: <pass>/50",
    )
    for path in CURRENT_STATUS_DOCS:
        content = path.read_text()
        assert not any(token in content for token in stale), path
