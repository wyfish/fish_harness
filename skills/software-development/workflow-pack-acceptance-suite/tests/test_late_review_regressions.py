"""Regressions for bypasses found by late independent review."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
ENFORCER = PACK / "workflow-shared-references/scripts/gate_enforcer.py"
SYNC = PACK / "scripts/sync-external-docs.py"


def load_enforcer():
    sys.path.insert(0, str(ENFORCER.parent))
    spec = importlib.util.spec_from_file_location("gate_enforcer_late_test", ENFORCER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def review(reviewer: str, role: str, fingerprint: str, evidence: str = "real") -> dict:
    values = {
        "independent": {"grep": "criterion -> source.py:1", "compile": "python compile completed successfully", "logic": "boundary invariant analyzed thoroughly", "runtime": "pytest focused probe returned one successful test"},
        "acceptance": {"acceptance_matrix": "all criteria map to independent evidence", "independent_evidence_refs": ["ind-a", "ind-b"], "gap_checks": "no uncovered criterion remains after conflict check"},
        "quality": {"automated_checks_ref": "automated/test-evidence.json", "manual_findings": "simplicity coupling and maintainability reviewed", "risk_findings": "no unresolved dependency secret or security risk"},
    }[role]
    if evidence == "placeholder":
        values = {key: (["placeholder"] if isinstance(value, list) else "placeholder") for key, value in values.items()}
    return {"reviewer": reviewer, "review_id": reviewer, "review_type": role, "primary_scope": reviewer if role == "independent" else None, "verdict": "PASS", "blocking_findings": 0, 
            "candidate_fingerprint": fingerprint, "evidence": values,
            "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
            "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"]}


def full_state(tmp_path: Path, *, fingerprint: str | None = None, evidence: str = "real") -> Path:
    state = tmp_path / ".hermes/state"
    (state / "tasks").mkdir(parents=True)
    (state / "reviews").mkdir()
    (state / "spec.md").write_text("approved design\n")
    (state / "plan.json").write_text('{"route":"full"}')
    (state / "tasks/task.json").write_text('{"status":"complete"}')
    (tmp_path / "source.py").write_text("VALUE = 1\n")
    actual = load_enforcer().compute_candidate_fingerprint(tmp_path, state)
    claimed = fingerprint or actual
    (state / "automated").mkdir()
    (state / "automated/test-evidence.json").write_text(json.dumps({
        "command": ["pytest", "focused"], "exit_code": 0,
        "output": "focused automated checks: 1 passed successfully",
        "candidate_fingerprint": claimed,
    }))
    for name, role in (("ind-a", "independent"), ("ind-b", "independent"), ("acceptance", "acceptance"), ("quality", "quality")):
        (state / f"reviews/{name}.json").write_text(json.dumps(review(name, role, claimed, evidence)))
    (state / "verification.json").write_text(json.dumps({"status":"COMPLETE", "verdict":"SATISFIED", "required_level":"L3", "observed_level":"L3", "candidate_fingerprint":claimed}))
    return state


def run_enforcer(tmp_path: Path, route: str = "full") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ENFORCER), "--route", route, "--json"], cwd=tmp_path, text=True, capture_output=True)


def test_forged_but_consistent_candidate_fingerprint_is_rejected(tmp_path: Path) -> None:
    full_state(tmp_path, fingerprint="forged-but-consistent")
    result = run_enforcer(tmp_path)
    assert result.returncode == 1
    assert "actual candidate fingerprint" in result.stdout.lower()


def test_structured_placeholder_review_evidence_is_rejected(tmp_path: Path) -> None:
    full_state(tmp_path, evidence="placeholder")
    result = run_enforcer(tmp_path)
    assert result.returncode == 1
    assert "invalid review" in result.stdout.lower()


def test_hotfix_rejects_l3_when_l4_required(tmp_path: Path) -> None:
    state = full_state(tmp_path)
    (state / "incident-brief.md").write_text("SEV1 incident\n")
    data = json.loads((state / "verification.json").read_text())
    data["required_level"] = "L4"
    (state / "verification.json").write_text(json.dumps(data))
    result = run_enforcer(tmp_path, "hotfix")
    assert result.returncode == 1
    assert "L3" in result.stdout and "L4" in result.stdout


def test_sync_check_fails_when_controlled_docs_missing(tmp_path: Path) -> None:
    result = subprocess.run([sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK), "--training-doc", str(tmp_path/"missing-a.md"), "--workflow-doc", str(tmp_path/"missing-b.md")], text=True, capture_output=True)
    assert result.returncode == 1
    assert "MISSING" in result.stdout


def test_sync_catches_hermes_pack_diagram_version_drift(tmp_path: Path) -> None:
    training = tmp_path / "training.md"
    workflow = tmp_path / "workflow.md"
    training.write_text("当前 Software Development Skills（v3.2.1，42 skills，33 个可执行脚本，16 个共享引用）\nHermes Pack (v3.2.0)\n")
    workflow.write_text("Hermes Software Development Skills（v3.2.1，42 skills）\nHermes Pack (v3.2.0)\n")
    result = subprocess.run([sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK), "--training-doc", str(training), "--workflow-doc", str(workflow)], text=True, capture_output=True)
    assert result.returncode == 1
    assert "DRIFT" in result.stdout


def test_sync_catches_current_skill_and_reference_prose_drift(tmp_path: Path) -> None:
    training = tmp_path / "training.md"
    workflow = tmp_path / "workflow.md"
    training.write_text(
        "当前 Software Development Skills（v3.2.1，42 skills，33 个可执行脚本，16 个共享引用）\n"
        "操作员扫描所有 39 个技能。\n共享规范索引：15 个引用文件。\n"
    )
    workflow.write_text("Hermes Software Development Skills（v3.2.1，42 skills）\n")
    result = subprocess.run([sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK), "--training-doc", str(training), "--workflow-doc", str(workflow)], text=True, capture_output=True)
    assert result.returncode == 1
    assert "stale prose" in result.stdout.lower()


def test_sync_catches_current_scope_scores(tmp_path: Path) -> None:
    training = tmp_path / "training.md"
    workflow = tmp_path / "workflow.md"
    training.write_text(
        "当前 Software Development Skills（v3.2.1，42 skills，33 个可执行脚本，16 个共享引用）\n"
        "内部工程方法成熟度：91/100。\n"
        "商业成熟度分层：受控客户交付81/100；公开规模化商业产品60/100。二者均不等于内部方法分数。\n"
        "多 Agent 协作：84/100，旧口径。\n"
    )
    workflow.write_text(
        "Hermes Software Development Skills（v3.2.1，42 skills）\n"
        "| 内部工程方法成熟度 | 91/100 |\n"
        "| 受控客户交付能力 | 81/100 |\n"
        "| 公开规模化商业产品 | 60/100 |\n"
        "| 多 Agent 协作 | 84/100 |\n"
    )
    result = subprocess.run(
        [sys.executable, str(SYNC), "--check", "--pack-dir", str(PACK),
         "--training-doc", str(training), "--workflow-doc", str(workflow)],
        text=True, capture_output=True,
    )
    assert result.returncode == 1
    assert result.stdout.count("DRIFT") == 2
