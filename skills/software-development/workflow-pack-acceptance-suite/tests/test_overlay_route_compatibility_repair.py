"""Exact overlay compatibility must preserve primary-route gates and audit scope."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / "workflow-shared-references/scripts"))
import lane_contract_validator as validator
import route_contracts
import test_route_contract_enforcement as legacy

MANIFEST = route_contracts.load_route_contracts()
OVERLAYS = [name for name, definition in MANIFEST["modes"].items()
            if definition.get("kind") == "overlay"]
DIFF = {"status": "KNOWN", "files": 0, "lines": 0,
        "files_list": [], "binary_files": []}


@pytest.mark.parametrize("mode", OVERLAYS)
@pytest.mark.parametrize("route", list(MANIFEST["routes"]))
@pytest.mark.parametrize("source", ["explicit", "plan"])
def test_overlay_allowed_routes_matrix(tmp_path, mode, route, source):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    if route == "hotfix":
        (state / "context.yaml").write_text("incident_id: fixture-incident\nincident_severity: SEV1\n")
    if source == "plan":
        (state / "plan.json").write_text(json.dumps({"mode": mode}))
    result = validator.validate_lane(route, state, DIFF,
                                     mode=mode if source == "explicit" else None)
    allowed = route in MANIFEST["modes"][mode]["allowed_routes"]
    assert result["valid"] is allowed, result["errors"]
    assert result["mode"] == mode  # An incompatible token is rejected, not repaired.
    assert result["lane"] == route
    assert result["contract"]["gates"] == MANIFEST["routes"][route]["gates"]
    if not allowed:
        assert result["errors"]


@pytest.mark.parametrize("mode", OVERLAYS)
@pytest.mark.parametrize("route", ["lean", "full"])
@pytest.mark.parametrize("stage", ["implementation", "release", "exit"])
def test_allowed_overlays_do_not_waive_inherited_gates(tmp_path, mode, route, stage):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    result = validator.validate_lane(route, state, DIFF, stage, mode,
                                     candidate_root=tmp_path)
    assert not result["valid"]
    assert any("spec" in error.lower() for error in result["errors"])
    assert any("Task plan" in error for error in result["errors"])
    if MANIFEST["routes"][route]["entry"].get("requires_tdd"):
        assert any("TDD" in error for error in result["errors"])
    assert result["contract"]["gates"] == MANIFEST["routes"][route]["gates"]
    if stage == "exit":
        assert any("review" in error.lower() for error in result["errors"])
        assert any("verification" in error.lower() for error in result["errors"])


@pytest.mark.parametrize("mode", OVERLAYS)
@pytest.mark.parametrize("stage", MANIFEST["stages"])
def test_audit_overlay_is_rejected_at_every_stage(tmp_path, mode, stage):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    result = validator.validate_lane("audit", state, DIFF, stage, mode,
                                     candidate_root=tmp_path)
    assert not result["valid"]
    assert "Mode not allowed for selected primary route" in result["errors"]
    assert result["mode"] == mode


@pytest.mark.parametrize("mode", ["ops_change", " ops-change", "ops-change ", "OPS-CHANGE"])
def test_overlay_tokens_are_never_normalized(tmp_path, mode):
    result = validator.validate_lane("full", tmp_path, DIFF, mode=mode)
    assert not result["valid"]
    assert any("Unknown mode" in error for error in result["errors"])
    assert result["mode"] is None


def test_legacy_audit_fixture_has_real_scope_and_excludes_report_state(tmp_path):
    legacy.test_investigation_and_audit_have_explicit_completion_semantics(tmp_path)
    state = tmp_path / ".hermes/state"
    baseline = json.loads((state / "audit-scope.json").read_text())
    assert baseline["candidate_root"] == str(tmp_path.resolve())
    assert baseline["paths"] == ["."]
    assert set(baseline["source_fingerprints_before"]) == {"source.py"}
    (state / "report-followup.md").write_text("Additional report evidence may change.\n")
    result = legacy._run(legacy.ENFORCER, tmp_path, "--route", "audit", "--json")
    assert result.returncode == 0, result.stdout + result.stderr
    (tmp_path / "source.py").write_text("VALUE = 2\n")
    result = legacy._run(legacy.ENFORCER, tmp_path, "--route", "audit", "--json")
    assert result.returncode == 1
    assert any("read-only violation" in error for error in json.loads(result.stdout)["errors"])
