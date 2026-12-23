"""D5 final closure: declarations cannot substitute for actual Green replay."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / "workflow-shared-references/scripts"))
import gate_enforcer as gate
from test_route_contract_enforcement import _full_state, TEST_GUARD_SECRET


def lawful_full_state(root, monkeypatch):
    """Upgrade the old declaration-only fixture with executed L3 evidence."""
    monkeypatch.setenv("HERMES_WORKFLOW_GUARD_SECRET", TEST_GUARD_SECRET)
    state = _full_state(root)
    # _full_state already captures an independent historical baseline and full runners.
    verify = json.loads((state / 'verification.json').read_text())
    verify['lane_id'] = 'final-closure-full'
    verify['green_contract_inputs']['lane_id'] = 'final-closure-full'
    (state / 'verification.json').write_text(json.dumps(verify))
    return state


@pytest.mark.parametrize("case", ["no-green-inputs", "deleted-green-output", "green-output-edited", "explicit-failed-guard"])
def test_final_must_not_close_without_live_green(tmp_path, monkeypatch, case):
    state = lawful_full_state(tmp_path, monkeypatch)
    assert gate.check_gates("full", state, tmp_path)["valid"]
    verify = json.loads((state / "verification.json").read_text())
    if case == "no-green-inputs":
        verify.pop("green_contract_inputs")
    elif case == "deleted-green-output":
        (state / "final-tests.json").unlink()
    elif case == "green-output-edited":
        (state / "final-tests.json").write_text('{"verdict":"UNSATISFIED"}')
    else:
        verify["green_contract_inputs"]["tool_guard_path"] = str(tmp_path / "missing-tool-guard.py")
    (state / "verification.json").write_text(json.dumps(verify))
    result = gate.check_gates("full", state, tmp_path)
    assert not result["valid"], json.dumps(result)
    assert result["gate_results"]["final-verification"]["status"] == "FAIL"


def test_complete_legal_final_retains_actual_l3_positive(tmp_path, monkeypatch):
    state = lawful_full_state(tmp_path, monkeypatch)
    result = gate.check_gates("full", state, tmp_path)
    assert result["valid"], result["errors"]


@pytest.mark.parametrize("field,value", [
    ("test_output_path", "../outside.json"),
    ("workspace_evidence", "workspace-one.json"),
    ("fast_lane", True),
    ("candidate_root", "/different-candidate"),
    ("state_dir", "/different-state"),
    ("lane_id", "different-lane"),
])
def test_green_inputs_cannot_escape_or_lower_final_route(tmp_path, monkeypatch, field, value):
    state = lawful_full_state(tmp_path, monkeypatch)
    verify = json.loads((state / "verification.json").read_text())
    verify["green_contract_inputs"][field] = value
    (state / "verification.json").write_text(json.dumps(verify))
    assert not gate.check_gates("full", state, tmp_path)["valid"]


def test_final_replays_instead_of_trusting_captured_green(tmp_path, monkeypatch):
    state = lawful_full_state(tmp_path, monkeypatch)
    evidence = json.loads((state / "final-tests.json").read_text())
    evidence["command"] = [sys.executable, "-c", "raise SystemExit(1)"]
    (state / "final-tests.json").write_text(json.dumps(evidence))
    assert not gate.check_gates("full", state, tmp_path)["valid"]


def test_final_explicit_unsatisfied_evidence_is_rejected(tmp_path, monkeypatch):
    state = lawful_full_state(tmp_path, monkeypatch)
    evidence = json.loads((state / "final-tests.json").read_text())
    evidence["verdict"] = "UNSATISFIED"
    (state / "final-tests.json").write_text(json.dumps(evidence))
    assert not gate.check_gates("full", state, tmp_path)["valid"]


def test_final_green_replay_cannot_recursively_invoke_gate(tmp_path, monkeypatch):
    state = lawful_full_state(tmp_path, monkeypatch)
    evidence = json.loads((state / "final-tests.json").read_text())
    evidence["command"] = [sys.executable, str(PACK / "workflow-shared-references/scripts/gate_enforcer.py"), "--route", "full", "--candidate-root", str(tmp_path), "--state-dir", str(state), "--json"]
    (state / "final-tests.json").write_text(json.dumps(evidence))
    run = subprocess.run([sys.executable, str(PACK / "workflow-shared-references/scripts/gate_enforcer.py"), "--route", "full", "--candidate-root", str(tmp_path), "--state-dir", str(state), "--json"], text=True, capture_output=True, timeout=20)
    assert run.returncode == 1
    assert not json.loads(run.stdout)["valid"]


def test_ai_release_review_template_matches_embedded_canon():
    template = (PACK / "dual-review/templates/review-packet-template.md").read_text()
    manifest = json.loads((PACK / "workflow-shared-references/references/route-contracts.json").read_text())
    assert manifest["routes"]["ai_release"]["dual_review_roles"] == []
    assert "| ai_release | 0 | 0 (embedded) | 0 (embedded) |" in template
