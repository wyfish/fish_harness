"""Negative regression tests for route, review, and verification enforcement."""
from __future__ import annotations

import importlib.util
import json
import hashlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch


PACK = Path(__file__).resolve().parents[2]
ENFORCER = PACK / "workflow-shared-references" / "scripts" / "gate_enforcer.py"
COMPLIANCE = PACK / "workflow-shared-references" / "scripts" / "gate_compliance.py"
LANE_VALIDATOR = PACK / "workflow-shared-references" / "scripts" / "lane_contract_validator.py"
MANIFEST = PACK / "workflow-shared-references" / "references" / "route-contracts.json"
ROUTER_SKILL = PACK / "engineering-workflow-router" / "SKILL.md"
FLOWCHART = PACK / "claw-inspired-operator" / "references" / "dispatch-flowchart.md"
LANE_CONTRACTS = PACK / "claw-inspired-operator" / "references" / "lane-contracts.md"
FAST_SKILL = PACK / "fast-path-execution" / "SKILL.md"
INVESTIGATION_SKILL = PACK / "systematic-debugging" / "SKILL.md"
AUDIT_SKILL = PACK / "security-review" / "SKILL.md"
AI_RELEASE_SKILL = PACK / "ai-product-release" / "SKILL.md"
TEST_GUARD_SECRET = "route-contract-test-secret"


def _lane_event(route: str, project_root: Path, *, secret: str = TEST_GUARD_SECRET) -> dict:
    spec = importlib.util.spec_from_file_location("route_contract_tool_guard", PACK / "scripts/tool-guard.py")
    assert spec and spec.loader
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    with patch.dict(os.environ, {
        "HERMES_HOME": str(project_root / "guard-home"),
        "HERMES_WORKFLOW_GUARD_SECRET": secret,
    }):
        return guard.write_lane_event(
            project_root / ".hermes/state", route, task="test task",
            session_id="route-contract-fixture", router_nonce="verified-nonce",
            project_root=str(project_root),
        )


def _execution_record(state: Path, fingerprint: str, name: str, command: list[str]) -> str:
    result = subprocess.run(command, cwd=state.parent.parent, capture_output=True, check=True)
    output = state / "automated" / f"{name}.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result.stdout + result.stderr)
    reference = f"automated/{name}.json"
    (state / reference).write_text(json.dumps({
        "command": command, "exit_code": result.returncode,
        "candidate_fingerprint": fingerprint,
        "output": output.read_text(),
        "output_ref": f"automated/{name}.txt",
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }))
    return reference


def _accepted_plan(route: str, ids: tuple[str, ...] = ("AC1",), **fields) -> dict:
    """Explicit fixture authority: the accepted source VALUE must remain 1."""
    return {"route": route, "plan_revision": "fixture-r1", "approved_by": "fixture-user",
            "acceptance_criteria": [
                {"id": ac, "text": f"Accepted {ac}: source VALUE remains integer 1",
                 "source_ref": "spec.md" if route == "full" else "spec-lite.md"}
                for ac in ids], **fields}


def _green_evidence(project_root: Path, state: Path, *, lane_id: str) -> None:
    """Capture real candidate tests and canonical dependencies for final Green replay."""
    import gate_enforcer
    route_spec = importlib.util.spec_from_file_location(
        "green_fixture_route_contracts", PACK / "workflow-shared-references/scripts/route_contracts.py")
    assert route_spec and route_spec.loader
    route_module = importlib.util.module_from_spec(route_spec)
    route_spec.loader.exec_module(route_module)
    dependencies = route_module.dependency_context()
    fingerprint_version = route_module.FINGERPRINT_VERSION

    from green_fixture_helpers import candidate_command, capture_runner, SOURCE_CONTRACT
    candidate_command(project_root, SOURCE_CONTRACT)
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-v"]
    plan_path = state / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan["verification_scope"] = {
        "packages": [{"id": "fixture-source", "command": command, "cwd": str(project_root), "test_root": "."}],
        "workspace": {"command": command, "cwd": str(project_root)},
        "cross_package_checks": [],
    }
    plan_path.write_text(json.dumps(plan))
    fingerprint = gate_enforcer.compute_candidate_fingerprint(project_root, state)
    # Capture genuine earlier execution first; never rewrite retained historical bytes.
    from datetime import datetime, timezone
    from uuid import uuid4
    names = (["baseline.json"] if not (state / "baseline.json").exists() else []) + [
        "final-tests.json", "workspace-one.json", "workspace-two.json"]
    for name in names:
        started_at = datetime.now(timezone.utc).isoformat()
        run, machine = capture_runner(command, project_root, state)
        output = run.stdout + run.stderr
        output_ref = name.replace(".json", ".raw")
        (state / output_ref).write_text(output)
        evidence = {
            "execution_id": str(uuid4()), "started_at": started_at,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "command": command, "cwd": str(project_root), "state_dir": str(state), "lane_id": lane_id,
            "exit_code": run.returncode, "machine": machine,
            "output": output, "output_ref": output_ref,
            "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
            "dependency_context": dependencies,
            "fingerprint_version": fingerprint_version,
            "candidate_fingerprint": fingerprint,
            "output_normalization": "runner-elapsed-v1",
            "tests_passed": machine["passed"], "tests_total": machine["total"], "tests_failed": machine["failed"],
        }
        (state / name).write_text(json.dumps(evidence))
    verification_path = state / "verification.json"
    verification = json.loads(verification_path.read_text())
    verification.update(dependency_context=dependencies, fingerprint_version=fingerprint_version,
                        lane_id=lane_id, green_contract_inputs={
        "candidate_root": str(project_root), "state_dir": str(state), "lane_id": lane_id,
        "test_output_path": "final-tests.json",
        "workspace_evidence": ["workspace-one.json", "workspace-two.json"],
        "regression_baseline": "baseline.json",
    })
    verification_path.write_text(json.dumps(verification))


def _review(reviewer: str, review_type: str) -> dict:
    evidence = {
        "independent": {"grep": "criterion -> source.py:1", "compile": "python compile completed without errors", "logic": "boundary analysis confirmed expected behavior", "runtime": "focused runtime probe returned expected value"},
        "acceptance": {"acceptance_matrix": "all criteria map to independent evidence", "independent_evidence_refs": ["independent-a", "independent-b"], "gap_checks": "no uncovered acceptance gap remains"},
        "quality": {"automated_checks_ref": "automated/test-evidence.json", "manual_findings": "simplicity coupling and maintainability reviewed", "risk_findings": "no unresolved security or dependency risk"},
    }[review_type]
    return {
        "reviewer": reviewer,
        "review_id": reviewer,
        "review_type": review_type,
        "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
        "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"],
        "blocking_findings": 0,
        "primary_scope": reviewer if review_type == "independent" else None,
        "verdict": "PASS",
        "candidate_fingerprint": "candidate-1",
        "evidence": evidence,
    }


def _full_state(tmp_path: Path, *, observed_level: str = "L3") -> Path:
    state = tmp_path / ".hermes" / "state"
    (state / "tasks").mkdir(parents=True)
    (state / "reviews").mkdir()
    (state / "spec.md").write_text("# Accepted fixture request\nThe source VALUE must remain integer 1.\n")
    (state / "plan.json").write_text(json.dumps(_accepted_plan("full", implementer_id="fixture-implementer")))
    (state / "lane_event.json").write_text(json.dumps(_lane_event("full", tmp_path)))
    (state / "tasks" / "task.json").write_text('{"id":"task", "status":"complete", "plan_revision":"fixture-r1"}')
    (state / "tdd.json").write_text(json.dumps({
        "status": "SKIPPED", "waiver": {
            "reason": "Contract fixture setup exercises existing code rather than production development",
            "approved_by": "test fixture contract",
        },
    }))
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    sys.path.insert(0, str(ENFORCER.parent))
    import gate_enforcer
    from green_fixture_helpers import candidate_command, SOURCE_CONTRACT
    candidate_command(tmp_path, SOURCE_CONTRACT)
    fingerprint = gate_enforcer.compute_candidate_fingerprint(tmp_path, state)
    compile_ref = _execution_record(state, fingerprint, "compile", [
        sys.executable, "-c",
        "from pathlib import Path; compile(Path('source.py').read_text(), 'source.py', 'exec'); print('Source compilation completed without syntax errors')",
    ])
    runtime_ref = _execution_record(state, fingerprint, "test-evidence", [
        sys.executable, "-c",
        "import runpy; assert runpy.run_path('source.py')['VALUE'] == 1; print('Runtime source value assertion completed successfully')",
    ])
    for name, kind in (
        ("independent-a", "independent"),
        ("independent-b", "independent"),
        ("acceptance", "acceptance"),
        ("quality", "quality"),
    ):
        review = _review(name, kind)
        review["plan_revision"] = "fixture-r1"
        review["candidate_fingerprint"] = fingerprint
        if kind == "independent":
            review["execution_refs"] = {"compile": compile_ref, "runtime": runtime_ref}
        (state / "reviews" / f"{name}.json").write_text(json.dumps(review))
    (state / "verification.json").write_text(json.dumps({
        "status": "COMPLETE",
        "verdict": "SATISFIED",
        "verifier_id": "fixture-final-verifier",
        "required_level": "L3",
        "observed_level": observed_level,
        "candidate_fingerprint": fingerprint,
    }))
    _green_evidence(tmp_path, state, lane_id="route-contract-full")
    return state


def _run(script: Path, tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args], cwd=tmp_path,
        text=True, capture_output=True, check=False,
        env={**os.environ, "HERMES_WORKFLOW_GUARD_SECRET": TEST_GUARD_SECRET},
    )


def test_manifest_is_single_source_for_all_route_tools() -> None:
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["schema_version"] == 3
    assert set(manifest["routes"]) == {
        "fast", "exploratory", "investigation", "lean", "full", "hotfix", "ai_release", "audit"
    }
    assert manifest["routes"]["lean"]["gates"] == [
        "spec", "plan", "independent-review", "dual-review", "final-verification"
    ]
    assert manifest["routes"]["full"]["independent_review_count"] == 2
    assert manifest["review_evidence_by_role"] == {
        "independent": ["grep", "compile", "logic", "runtime"],
        "acceptance": ["acceptance_matrix", "independent_evidence_refs", "gap_checks"],
        "quality": ["automated_checks_ref", "manual_findings", "risk_findings"],
    }
    for script in (ENFORCER, COMPLIANCE, LANE_VALIDATOR):
        text = script.read_text()
        assert "load_route_contracts" in text
        assert "GATE_REQUIREMENTS =" not in text
        assert "LANE_CONTRACTS =" not in text
        assert "GATES =" not in text


def test_router_docs_project_the_registry_and_gate_order() -> None:
    registry = set(json.loads(MANIFEST.read_text())["routes"])
    router = ROUTER_SKILL.read_text()
    flowchart = FLOWCHART.read_text()
    contracts = LANE_CONTRACTS.read_text()

    for route in registry:
        import re
        assert re.search(r"\|\s*`?" + re.escape(route) + r"`?\s*\|", router)
        assert f"**{route}**" in flowchart
    assert "all eight routes" in router
    assert "eight-route** dispatch architecture" in flowchart
    assert "route-contracts.json" in flowchart
    assert "route-contracts.json" in contracts
    assert flowchart.index("independent review ×1") < flowchart.index("dual-review\\n(acceptance + quality)")
    full_section = flowchart[flowchart.index("subgraph FULL_GATES"):]
    assert full_section.index("independent review ×2") < full_section.index("dual-review\\n(acceptance + quality)")


def test_route_docs_preserve_fast_investigation_audit_and_ai_semantics() -> None:
    fast = FAST_SKILL.read_text()
    investigation = INVESTIGATION_SKILL.read_text()
    audit = AUDIT_SKILL.read_text()
    ai_release = AI_RELEASE_SKILL.read_text()

    assert "Do not load final-verification skill or add dual-review" in fast
    assert "diagnosis-only" in investigation
    assert "Do not edit production code" in investigation
    assert "enter through the `audit` route" in audit
    assert "Phase 2: GATE" in ai_release
    assert "Phase 3: DATA" in ai_release


def test_full_positive_fixture_is_accepted(tmp_path: Path) -> None:
    _full_state(tmp_path)
    result = _run(ENFORCER, tmp_path, "--route", "full", "--json")
    report = json.loads(result.stdout)
    assert result.returncode == 0, report["errors"]
    assert report["valid"] is True


def test_full_rejects_l0_when_l3_is_required(tmp_path: Path) -> None:
    _full_state(tmp_path, observed_level="L0")
    result = _run(ENFORCER, tmp_path, "--route", "full", "--json")
    report = json.loads(result.stdout)
    assert result.returncode == 1
    assert report["valid"] is False
    assert any("L0" in error and "L3" in error for error in report["errors"])


def test_full_requires_two_independent_reviews_plus_dual_review(tmp_path: Path) -> None:
    state = _full_state(tmp_path)
    (state / "reviews" / "independent-b.json").unlink()
    result = _run(ENFORCER, tmp_path, "--route", "full", "--json")
    report = json.loads(result.stdout)
    assert result.returncode == 1
    assert any("independent" in error.lower() and "1/2" in error for error in report["errors"])


def test_review_roles_cannot_be_satisfied_by_arbitrary_distinct_names(tmp_path: Path) -> None:
    state = _full_state(tmp_path)
    for path in (state / "reviews").glob("*.json"):
        data = json.loads(path.read_text())
        data.pop("review_type")
        path.write_text(json.dumps(data))
    result = _run(ENFORCER, tmp_path, "--route", "full", "--json")
    assert result.returncode == 1
    assert json.loads(result.stdout)["valid"] is False


def test_compliance_rejects_placeholder_evidence(tmp_path: Path) -> None:
    state = tmp_path / ".hermes" / "state"
    state.mkdir(parents=True)
    for name in ("design-spec", "plan", "tdd", "independent-review", "dual-review", "final-verification"):
        (state / f"{name}.md").write_text(f"# {name}\nplaceholder evidence only\n")
    result = _run(COMPLIANCE, tmp_path, "--route", "full", "--evidence", str(state), "--ci", "--json")
    report = json.loads(result.stdout)
    assert result.returncode == 1
    assert report["compliant"] is False


def test_lane_contract_reports_independent_review_gate(tmp_path: Path) -> None:
    state = tmp_path / ".hermes" / "state"
    state.mkdir(parents=True)
    (state / "spec-lite.md").write_text("# spec\n")
    (state / "plan.json").write_text("{}")
    result = _run(LANE_VALIDATOR, tmp_path, "--lane", "lean", "--state-dir", str(state), "--json")
    report = json.loads(result.stdout)
    assert "independent-review" in report["contract"]["gates"]


def test_investigation_and_audit_have_explicit_completion_semantics(tmp_path: Path) -> None:
    state = tmp_path / ".hermes" / "state"
    state.mkdir(parents=True)
    (state / "lane_event.json").write_text(json.dumps(_lane_event("investigation", tmp_path)))
    (state / "investigation-closeout.json").write_text(json.dumps({
        "decision": "handoff",
        "diagnosis": "The reproduction isolates the defect to the parser boundary.",
        "evidence": ["repro command returned the documented failure"],
        "handoff_target": "lean",
    }))
    result = _run(ENFORCER, tmp_path, "--route", "investigation", "--json")
    assert result.returncode == 0
    (state / "lane_event.json").write_text(json.dumps(_lane_event("audit", tmp_path)))
    source = tmp_path / "source.py"
    source.write_text("VALUE = 1\n")
    (state / "audit-scope.json").write_text(json.dumps({
        "candidate_root": str(tmp_path.resolve()),
        "paths": ["."],
        "source_fingerprints_before": {
            "source.py": hashlib.sha256(source.read_bytes()).hexdigest(),
        },
    }))
    (state / "audit-report.json").write_text(json.dumps({
        "scope": ".",
        "evidence": ["source.py inspected; report/state evidence excluded from controlled scope"],
        "findings": [{"severity": "P1", "detail": "missing acceptance proof"}],
        "handoff": "open a lean remediation task",
    }))
    result = _run(ENFORCER, tmp_path, "--route", "audit", "--json")
    assert result.returncode == 0, result.stdout + result.stderr


def test_investigation_and_audit_reject_existence_only_artifacts(tmp_path: Path) -> None:
    state = tmp_path / ".hermes" / "state"
    state.mkdir(parents=True)
    (state / "lane_event.json").write_text(json.dumps(_lane_event("investigation", tmp_path)))
    (state / "investigation-closeout.json").write_text(json.dumps({"decision": "handoff"}))
    result = _run(ENFORCER, tmp_path, "--route", "investigation", "--json")
    assert result.returncode == 1
    assert any("diagnosis" in error.lower() for error in json.loads(result.stdout)["errors"])

    (state / "lane_event.json").write_text(json.dumps(_lane_event("audit", tmp_path)))
    (state / "audit-report.md").write_text("# Audit\nEvidence and findings\n")
    result = _run(ENFORCER, tmp_path, "--route", "audit", "--json")
    assert result.returncode == 1
    assert any("structured" in error.lower() for error in json.loads(result.stdout)["errors"])


def _git_repo(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "init", "-q"], cwd=path, check=True, env=env)
    for name, content in files.items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=env)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=path, check=True, env=env)
    return path


def test_lane_contract_diff_scope_binds_candidate_root(tmp_path: Path) -> None:
    """A clean cwd must not report zero scope for a changed candidate elsewhere."""
    clean = _git_repo(tmp_path / "clean", {"clean.py": "VALUE = 1\n"})
    candidate = _git_repo(tmp_path / "candidate", {f"src/m{i}.py": "v = 1\n" * 10 for i in range(5)})
    for i in range(5):
        (candidate / f"src/m{i}.py").write_text("v = 2\n" * 6)

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(LANE_VALIDATOR), *args], cwd=clean, text=True,
            capture_output=True, check=False,
            env={**os.environ, "HERMES_WORKFLOW_GUARD_SECRET": TEST_GUARD_SECRET},
        )

    unbound = run("--lane", "fast", "--git-diff", "--json")
    assert json.loads(unbound.stdout)["valid"] is True  # cwd is clean: scope is the cwd's

    bound = run("--lane", "fast", "--git-diff", "--candidate-root", str(candidate), "--json")
    report = json.loads(bound.stdout)
    assert bound.returncode == 1
    assert any("Too many files" in error for error in report["errors"])


def test_forbidden_surface_matching_is_token_aware() -> None:
    scripts = PACK / "workflow-shared-references" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import lane_contract_validator

    # Ordinary prose words that merely contain the surface string are not surfaces.
    assert lane_contract_validator._surface_match(["src/author.py"], ["auth"]) == []
    assert lane_contract_validator._surface_match(["docs/authoring-guide.md"], ["auth"]) == []
    # Real auth surfaces still match, including renamed, prefixed and auth-model forms.
    for surface in ("src/auth/session.py", "AuthService.ts", "oauth2.py", "src/authentication.py",
                    "docs/authority.md", "src/main/java/x/security/Authority.java",
                    "config/security/authorities.yml"):
        assert lane_contract_validator._surface_match([surface], ["auth"]) == [f"{surface} (matches 'auth')"]
    assert lane_contract_validator._surface_match(["src/billing/invoice.py"], ["billing"])
    assert lane_contract_validator._surface_match(["./db/database/migration/0001_init.py"], ["database/migration"])


def test_forbidden_surface_wiring_refuses_only_real_surfaces(tmp_path: Path) -> None:
    """The contract's forbidden_surfaces must reach _surface_match through validate_lane."""
    repo = _git_repo(tmp_path / "wired", {"src/author.py": "VALUE = 1\n", "src/auth/session.py": "TOKEN = 1\n"})
    (repo / "src/author.py").write_text("VALUE = 2\n")
    (repo / "src/auth/session.py").write_text("TOKEN = 2\n")
    result = subprocess.run(
        [sys.executable, str(LANE_VALIDATOR), "--lane", "fast", "--git-diff", "--candidate-root", str(repo), "--json"],
        cwd=repo, text=True, capture_output=True, check=False,
        env={**os.environ, "HERMES_WORKFLOW_GUARD_SECRET": TEST_GUARD_SECRET},
    )
    report = json.loads(result.stdout)
    surfaces = [error for error in report["errors"] if "Forbidden surface" in error]
    assert result.returncode == 1
    assert len(surfaces) == 1, report["errors"]
    assert "src/auth/session.py" in surfaces[0]
    assert "src/author.py" not in surfaces[0]
