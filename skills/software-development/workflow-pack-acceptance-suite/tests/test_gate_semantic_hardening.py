"""Late gate hardening: semantic evidence, role allowlist, and waiver schema."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from test_gate_enforcer import load_enforcer, report, state as gate_state


def state(tmp_path: Path) -> Path:
    """Keep each negative mutation isolated from a genuinely accepted baseline."""
    root = gate_state(tmp_path)
    from test_gate_enforcer import TEST_GUARD_SECRET
    from test_route_contract_enforcement import _execution_record, _lane_event
    _lane_event("lean", tmp_path, secret=TEST_GUARD_SECRET)
    plan = json.loads((root / "plan.json").read_text())
    plan["implementer_id"] = "fixture-implementer"
    (root / "plan.json").write_text(json.dumps(plan))
    fingerprint = load_enforcer().compute_candidate_fingerprint(tmp_path, root)
    compile_ref = _execution_record(root, fingerprint, "semantic-compile", [
        sys.executable, "-c",
        "from pathlib import Path; compile(Path('source.py').read_text(), 'source.py', 'exec'); print('Source compilation completed without syntax errors')",
    ])
    runtime_ref = _execution_record(root, fingerprint, "semantic-runtime", [
        sys.executable, "-c",
        "import runpy; assert runpy.run_path('source.py')['VALUE'] == 1; print('Runtime source value assertion completed successfully')",
    ])
    for path in (root / "reviews").glob("*.json"):
        review = json.loads(path.read_text())
        review["candidate_fingerprint"] = fingerprint
        if review["review_type"] == "independent":
            review["execution_refs"] = {"compile": compile_ref, "runtime": runtime_ref}
        elif review["review_type"] == "quality":
            review["evidence"]["automated_checks_ref"] = runtime_ref
        path.write_text(json.dumps(review))
    verification_path = root / "verification.json"
    verification = json.loads(verification_path.read_text())
    verification.update(candidate_fingerprint=fingerprint, verifier_id="fixture-final-verifier")
    verification_path.write_text(json.dumps(verification))
    from test_route_contract_enforcement import _green_evidence
    _green_evidence(tmp_path, root, lane_id="semantic-hardening-lean")
    result, output = report(tmp_path)
    assert result.returncode == 0, output["errors"]
    assert output["valid"] is True
    return root


def test_generic_pass_and_prefixed_placeholder_evidence_are_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    for value in ("compile PASS", "placeholder evidence details"):
        data = json.loads((root / "reviews/quality.json").read_text())
        data["evidence"] = {kind: value for kind in ("automated_checks_ref", "manual_findings", "risk_findings")}
        (root / "reviews/quality.json").write_text(json.dumps(data))
        result, output = report(tmp_path)
        assert result.returncode == 1
        assert any("Invalid review JSON or schema" in error for error in output["errors"])


def test_unknown_review_type_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    data = json.loads((root / "reviews/quality.json").read_text())
    data["review_type"] = "observer"
    (root / "reviews/quality.json").write_text(json.dumps(data))
    result, output = report(tmp_path)
    assert result.returncode == 1
    assert any("Invalid review JSON or schema" in error for error in output["errors"])


def test_incomplete_l4_waiver_is_rejected(tmp_path: Path) -> None:
    root = state(tmp_path)
    verification = json.loads((root / "verification.json").read_text())
    verification.update({"status": "COMPLETE-WITH-CONDITIONS", "required_level": "L4", "observed_level": "L4"})
    verification["waiver"] = {
        "residual_risk": "bounded availability delay",
        "accepted_by": "incident commander",
        "accepted_at": datetime.now(timezone.utc).isoformat(),
        "remediation": "rerun the blocked check",
        "remediation_due": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "re_verify_required": True,
    }
    (root / "verification.json").write_text(json.dumps(verification))
    enforcer = load_enforcer()
    fingerprint = enforcer.compute_candidate_fingerprint(tmp_path, root)
    verification["candidate_fingerprint"] = fingerprint
    (root / "verification.json").write_text(json.dumps(verification))
    result = enforcer.check_gates("hotfix", root, tmp_path)
    assert result["valid"] is False
    assert any("valid, unexpired L4 waiver" in error for error in result["errors"])


def test_complete_with_conditions_requires_l4_and_valid_waiver(tmp_path: Path) -> None:
    root = state(tmp_path)
    verification = json.loads((root / "verification.json").read_text())
    verification["status"] = "COMPLETE-WITH-CONDITIONS"
    (root / "verification.json").write_text(json.dumps(verification))
    result, _ = report(tmp_path)
    assert result.returncode == 1
