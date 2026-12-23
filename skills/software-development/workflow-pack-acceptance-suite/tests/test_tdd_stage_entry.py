"""Implementation may enter after real RED; release still requires real GREEN."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / "workflow-shared-references/scripts"))
import lane_contract_validator as validator

DIFF = {"status": "KNOWN", "files": 1, "lines": 10,
        "files_list": ["source.py"], "binary_files": []}


def test_real_red_with_green_plan_allows_implementation(tmp_path):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (state / "spec.md").write_text("# Approved minimal behavior change\n")
    (state / "plan.json").write_text(json.dumps({"route": "full"}))
    command = [sys.executable, "-c", "assert False, 'expected RED regression'"]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True)
    assert result.returncode != 0
    output = result.stdout + result.stderr
    (state / "red-output.txt").write_bytes(output)
    (state / "red-execution.json").write_text(json.dumps({
        "command": command,
        "cwd": str(tmp_path.resolve()),
        "exit_code": result.returncode,
        "output_ref": "red-output.txt",
        "output_sha256": hashlib.sha256(output).hexdigest(),
    }))
    (state / "tdd.json").write_text(json.dumps({
        "status": "RED",
        "red_ref": "red-execution.json",
        "green_command": command,
    }))
    implementation = validator.validate_lane("full", state, DIFF, "implementation")
    assert implementation["valid"], implementation["errors"]
    release = validator.validate_lane("full", state, DIFF, "release")
    assert not release["valid"]
    assert any("TDD" in error for error in release["errors"])


def execution(state, cwd, name, *, red):
    import importlib.util
    spec = importlib.util.spec_from_file_location("fixture_tdd_runner", PACK / "final-verification/scripts/green_contract_validator.py")
    assert spec and spec.loader
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    plan_path = state / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan.setdefault("tasks", [{"id": "fixture-tdd"}])
    plan_path.write_text(json.dumps(plan))
    (state / "tdd-task.json").write_text('{"id":"fixture-tdd"}')
    (cwd / "fixture_value.py").write_text("value = " + ("0" if red else "1") + "\n")
    test_path = cwd / "test_fixture_tdd.py"
    if not test_path.exists():
        test_path.write_text("from fixture_value import value\ndef test_expected_behavior():\n    assert value == 1\n")
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_fixture_tdd.py"]
    red_refs = [p.name for p in state.glob("*.json") if json.loads(p.read_text()).get("phase") == "RED"]
    record = runner.record_tdd_execution(command, cwd, state, phase="RED" if red else "GREEN",
                                        source_files=["fixture_value.py", "test_fixture_tdd.py"],
                                        task_ref="tdd-task.json", plan_ref="plan.json",
                                        red_ref=red_refs[0] if red_refs else None)
    (state / ("red.json" if red else "green.json")).rename(state / f"{name}.json")
    return f"{name}.json", record


@pytest.fixture
def evidence(tmp_path):
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (state / "spec.md").write_text("# Approved behavior change\n")
    (state / "plan.json").write_text(json.dumps({"route": "full"}))
    red_ref, red = execution(state, tmp_path, "red", red=True)
    green_ref, green = execution(state, tmp_path, "green", red=False)
    packet = {"status": "GREEN", "red_ref": red_ref, "green_ref": green_ref,
              "green_command": green["command"]}
    (state / "tdd.json").write_text(json.dumps(packet))
    return state, packet, red, green


@pytest.mark.parametrize("mode", ["standard", "refactor", "ops-change"])
@pytest.mark.parametrize("stage", ["release", "exit"])
def test_verified_green_is_valid_at_release_and_exit(evidence, mode, stage):
    state, _, _, _ = evidence
    assert validator.tdd_valid(state, mode, stage)


@pytest.mark.parametrize("status", ["GREEN", "PASS"])
def test_verified_green_or_pass_cannot_enter_implementation(evidence, status):
    state, packet, _, _ = evidence
    packet["status"] = status
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard", "implementation")
    result = validator.validate_lane("full", state, DIFF, "implementation")
    assert not result["valid"]
    assert any("TDD" in error for error in result["errors"])


@pytest.mark.parametrize("stage", ["release", "exit"])
def test_real_red_never_satisfies_exit(evidence, stage):
    state, packet, _, _ = evidence
    packet["status"] = "RED"
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard", stage)
    result = validator.validate_lane("full", state, DIFF, stage)
    assert not result["valid"]
    assert any("TDD" in error for error in result["errors"])


@pytest.mark.parametrize("green_command", [None, "pytest -q", [], [""], ["TODO"], [False]])
def test_red_requires_explicit_nonplaceholder_green_argv(evidence, green_command):
    state, packet, _, _ = evidence
    packet.update(status="RED", green_command=green_command)
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard", "implementation")


@pytest.mark.parametrize("phase", ["red", "green"])
@pytest.mark.parametrize("mutation", ["missing", "tampered", "placeholder", "empty-output",
                                      "missing-output", "hash", "exit", "bool-exit", "argv",
                                      "cwd", "traversal", "absolute", "symlink"])
def test_missing_or_invalid_execution_never_passes(evidence, phase, mutation, tmp_path):
    state, packet, red, green = evidence
    record = red if phase == "red" else green
    path = state / packet[f"{phase}_ref"]
    if mutation == "missing":
        path.unlink()
    elif mutation in {"tampered", "empty-output", "placeholder", "missing-output"}:
        output = state / record["output_ref"]
        if mutation == "missing-output":
            output.unlink()
        else:
            content = {"tampered": b"changed output without updating hash",
                       "empty-output": b"", "placeholder": b"TODO"}[mutation]
            output.write_bytes(content)
            if mutation != "tampered":
                record["output_sha256"] = hashlib.sha256(content).hexdigest()
    elif mutation == "hash":
        record["output_sha256"] = "wrong hash"
    elif mutation == "exit":
        record["exit_code"] = 0 if phase == "red" else 1
    elif mutation == "bool-exit":
        record["exit_code"] = True if phase == "red" else False
    elif mutation == "argv":
        record["command"] = "pytest -q"
    elif mutation == "cwd":
        record["cwd"] = "relative"
    elif mutation == "traversal":
        packet[f"{phase}_ref"] = "../outside.json"
    elif mutation == "absolute":
        packet[f"{phase}_ref"] = str(path)
    elif mutation == "symlink":
        outside = tmp_path / "outside.json"
        outside.write_text(json.dumps(record))
        path.unlink()
        path.symlink_to(outside)
    if path.exists() and mutation not in {"missing", "symlink"}:
        path.write_text(json.dumps(record))
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard")
    if phase == "red":
        packet["status"] = "RED"
        (state / "tdd.json").write_text(json.dumps(packet))
        assert not validator.tdd_valid(state, "standard", "implementation")


@pytest.mark.parametrize("status", ["GREEN", "PASS"])
def test_legacy_string_placeholders_are_not_execution_records(evidence, status):
    state, _, _, _ = evidence
    (state / "tdd.json").write_text(json.dumps({"status": status,
                                               "red_ref": "red", "green_ref": "green"}))
    assert not validator.tdd_valid(state, "standard")


@pytest.mark.parametrize("stage", ["release", "exit"])
def test_explicit_waiver_keeps_refactor_requirements(evidence, stage):
    state, _, _, _ = evidence
    waiver = {"reason": "Contract fixtures exercise existing code", "approved_by": "test contract"}
    packet = {"status": "SKIPPED", "waiver": waiver}
    (state / "tdd.json").write_text(json.dumps(packet))
    assert validator.tdd_valid(state, "standard", stage)
    assert validator.tdd_valid(state, "ops-change", stage)
    assert not validator.tdd_valid(state, "refactor", stage)
    waiver.update(behavior_preserving=True, no_api_change=True)
    (state / "tdd.json").write_text(json.dumps(packet))
    assert validator.tdd_valid(state, "refactor", stage)
    del waiver["approved_by"]
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "refactor", stage)


def test_standard_mode_waiver_cannot_replace_red_at_implementation(evidence):
    """The default mode has no structured TDD-skip declaration, so RED stays mandatory.

    Overlay modes that do declare `tdd_skip_requires_structured_waiver` keep their
    documented waiver path at implementation.
    """
    state, _, _, _ = evidence
    (state / "tdd.json").write_text(json.dumps({
        "status": "SKIPPED",
        "waiver": {"reason": "self filled", "approved_by": "self",
                   "behavior_preserving": True, "no_api_change": True},
    }))
    assert not validator.tdd_valid(state, "standard", "implementation")
    assert validator.tdd_valid(state, "doc-only", "implementation")


def test_exit_gate_itself_rejects_red_and_accepts_verified_green(tmp_path):
    import test_route_contract_enforcement as legacy
    import gate_enforcer
    state = legacy._full_state(tmp_path)
    red_ref, _ = execution(state, tmp_path, "tdd-red", red=True)
    green_ref, green = execution(state, tmp_path, "tdd-green", red=False)
    packet = {"status": "RED", "red_ref": red_ref, "green_ref": green_ref,
              "green_command": green["command"]}
    (state / "tdd.json").write_text(json.dumps(packet))
    failed = gate_enforcer.check_gates("full", state, tmp_path)
    assert failed["checks"]["tdd"] == "FAIL"
    packet["status"] = "GREEN"
    (state / "tdd.json").write_text(json.dumps(packet))
    passed = gate_enforcer.check_gates("full", state, tmp_path)
    assert passed["checks"]["tdd"] == "PASS", passed["errors"]


def test_green_plan_and_record_must_match(evidence, tmp_path):
    state, packet, _, green = evidence
    packet["green_command"] = [sys.executable, "-c", "print('another command')"]
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard")
    packet["green_command"] = green["command"]
    other = tmp_path / "other-cwd"
    other.mkdir()
    green["cwd"] = str(other.resolve())
    (state / packet["green_ref"]).write_text(json.dumps(green))
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard")


def test_negative_exit_is_not_an_observed_red(evidence):
    state, packet, red, _ = evidence
    red["exit_code"] = -9
    (state / packet["red_ref"]).write_text(json.dumps(red))
    packet["status"] = "RED"
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard", "implementation")


def test_pass_alias_still_requires_actual_green(evidence):
    state, packet, _, _ = evidence
    packet["status"] = "PASS"
    (state / "tdd.json").write_text(json.dumps(packet))
    assert validator.tdd_valid(state, "standard")
    (state / packet["green_ref"]).unlink()
    assert not validator.tdd_valid(state, "standard")


@pytest.mark.parametrize("status", ["GREEN", "PASS"])
@pytest.mark.parametrize("stage", ["implementation", "release", "exit"])
def test_green_reentry_requires_explicit_plan(evidence, status, stage):
    state, packet, _, _ = evidence
    packet["status"] = status
    del packet["green_command"]
    (state / "tdd.json").write_text(json.dumps(packet))
    assert not validator.tdd_valid(state, "standard", stage)


def test_validator_does_not_execute_record_commands(evidence, monkeypatch):
    state, _, _, _ = evidence
    def forbidden(*args, **kwargs):
        raise AssertionError("record commands must never be executed by validation")
    monkeypatch.setattr(subprocess, "run", forbidden)
    assert validator.tdd_valid(state, "standard")


def test_green_packet_cannot_enter_implementation(evidence, tmp_path):
    state, _, _, green = evidence
    actual = Path(green["cwd"])
    result = validator.validate_lane("full", state, DIFF, "implementation", candidate_root=actual)
    assert not result["valid"]
    assert any("TDD" in error for error in result["errors"])


def test_green_packet_is_bound_to_candidate_root(evidence, tmp_path):
    state, _, _, green = evidence
    actual = Path(green["cwd"])
    assert validator.validate_lane("full", state, DIFF, "release", candidate_root=actual)["valid"]
    other = tmp_path / "different-production-candidate"
    other.mkdir()
    result = validator.validate_lane("full", state, DIFF, "release", candidate_root=other)
    assert not result["valid"], "Scratch-local GREEN must not authorize a different production root"
    assert any("TDD" in error for error in result["errors"])


@pytest.mark.parametrize("phase", ["red", "green"])
def test_declared_candidate_root_must_match_execution_cwd(evidence, tmp_path, phase):
    state, packet, red, green = evidence
    record = red if phase == "red" else green
    record["candidate_root"] = str(tmp_path / "unrelated-candidate")
    (state / packet[f"{phase}_ref"]).write_text(json.dumps(record))
    if phase == "red":
        green["red_sha256"] = hashlib.sha256((state / packet["red_ref"]).read_bytes()).hexdigest()
        (state / packet["green_ref"]).write_text(json.dumps(green))
    assert not validator.tdd_valid(state, "standard")

