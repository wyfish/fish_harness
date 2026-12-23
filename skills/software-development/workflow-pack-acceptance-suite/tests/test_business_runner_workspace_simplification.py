"""AC4/AC5 proposed regressions; capture IDs via actual runner APIs, not stdout."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from test_final_green_closure_repair import lawful_full_state

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / "workflow-shared-references/scripts"))
import gate_enforcer as gate

spec = importlib.util.spec_from_file_location(
    "business_scope_green", PACK / "final-verification/scripts/green_contract_validator.py")
assert spec and spec.loader
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


def capture(root, state, command, name):
    """Capture real independent execution and retained runner identities."""
    from green_fixture_helpers import capture_evidence
    path = state / (name + '.json')
    evidence = capture_evidence(path, root, command, state)
    assert evidence['machine']['total'] > 0 and evidence['machine']['failed'] == evidence['machine']['errors'] == 0
    return path, evidence


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    state = tmp_path / ".hermes/state"
    state.mkdir(parents=True)
    (tmp_path / "value.py").write_text("VALUE = 1\n")
    (tmp_path / "test_candidate.py").write_text(
        "from pathlib import Path\nfrom value import VALUE\n"
        "def test_alpha():\n    assert VALUE == 1\n    assert not Path('.hermes/state/fail').exists()\n"
        "def test_beta():\n    assert VALUE > 0\n")
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    from green_fixture_helpers import configure_scope
    configure_scope(tmp_path, state, command)
    capture(tmp_path, state, command, 'baseline')
    return tmp_path, state, command


def evaluate(primary, reports, root, state):
    return green.evaluate_contract("L3", str(primary), [str(p) for p in reports], "main", None,
                                   regression_baseline=str(state / 'baseline.json'), candidate_root=root, state_dir=state)


def test_changed_noncritical_log_same_real_ids_and_results_is_accepted(candidate):
    root, state, command = candidate
    (root / "test_candidate.py").write_text(
        "import tempfile\nfrom value import VALUE\n"
        "def test_alpha():\n"
        "    with tempfile.TemporaryDirectory(dir='.hermes/state') as path:\n"
        "        print('noncritical workspace path: ' + path)\n"
        "        assert VALUE == 1\n")
    command.insert(5, "-s")
    path, evidence = capture(root, state, command, "primary")
    assert evidence["machine"]["test_ids"] == ["test_candidate.py::test_alpha"]
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "PASS"


def test_same_argv_same_file_same_count_changed_actual_test_id_is_rejected(candidate):
    root, state, command = candidate
    (root / "test_candidate.py").write_text(
        "from pathlib import Path\nfrom value import VALUE\n"
        "if Path('.hermes/state/switch-id').exists():\n"
        "    def test_beta(): assert VALUE == 1\n"
        "else:\n    def test_alpha(): assert VALUE == 1\n")
    path, evidence = capture(root, state, command, "primary")
    assert evidence["machine"]["test_ids"] == ["test_candidate.py::test_alpha"]
    (state / "switch-id").touch()
    replay_path, replay = capture(root, state, command, "changed-id-observed")
    assert replay["machine"]["test_ids"] == ["test_candidate.py::test_beta"]
    assert replay["machine"]["total"] == evidence["machine"]["total"] == 1
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


@pytest.mark.parametrize("field", ["tests_total", "tests_passed", "tests_failed", "machine.total"])
def test_forged_report_counts_are_rejected_against_actual_api(candidate, field):
    root, state, command = candidate
    path, evidence = capture(root, state, command, "primary")
    if field == "machine.total":
        evidence["machine"]["total"] += 100
    else:
        evidence[field] += 100
    path.write_text(json.dumps(evidence))
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


def test_legacy_quiet_report_without_retained_ids_fails_closed(candidate):
    root, state, command = candidate
    path, evidence = capture(root, state, command, "primary")
    evidence.pop("machine")
    path.write_text(json.dumps(evidence))
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


def test_one_workspace_report_covering_verified_primary_scope_is_sufficient(candidate):
    root, state, command = candidate
    primary, p = capture(root, state, command, "primary")
    report, w = capture(root, state, command, "workspace")
    assert p["machine"]["test_ids"] == w["machine"]["test_ids"]
    result = evaluate(primary, [report], root, state)
    assert result["verdict"] == "SATISFIED", result["missing"]


def test_two_workspace_reports_repeating_subset_do_not_cover_primary_scope(candidate):
    root, state, command = candidate
    primary, p = capture(root, state, command, "primary")
    narrow = [*command, "test_candidate.py::test_alpha"]
    first, a = capture(root, state, narrow, "workspace-one")
    second, b = capture(root, state, narrow, "workspace-two")
    assert set(a["machine"]["test_ids"]) == set(b["machine"]["test_ids"]) < set(p["machine"]["test_ids"])
    result = evaluate(primary, [first, second], root, state)
    assert result["verdict"] == "UNSATISFIED"


def test_real_assertion_failure_still_rejects_replay(candidate):
    root, state, command = candidate
    path, evidence = capture(root, state, command, "primary")
    (state / "fail").touch()
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


def test_unsupported_successful_inline_command_is_not_runner_provenance(candidate):
    root, state, command = candidate
    path, evidence = capture(root, state, command, "primary")
    unsupported = [sys.executable, "-B", "-c", "assert 1 == 1; print('successful inline assertions are not a supported runner')"]
    run = subprocess.run(unsupported, cwd=root, capture_output=True, text=True, check=True)
    evidence.update(command=unsupported, output=run.stdout + run.stderr)
    path.write_text(json.dumps(evidence))
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


def test_candidate_source_drift_still_rejects_provenance(candidate):
    root, state, command = candidate
    path, evidence = capture(root, state, command, "primary")
    (root / "value.py").write_text("VALUE = 2\n")
    assert green.check_test_provenance(str(path), candidate_root=root, state_dir=state)[0] == "FAIL"


@pytest.fixture
def full_with_real_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    state = lawful_full_state(tmp_path, monkeypatch)
    result = gate.check_gates("full", state, tmp_path)
    assert result["valid"], result["errors"]
    return tmp_path, state


@pytest.mark.parametrize("artifact", ["test-results.xml", "coverage.json", ".coverage"])
def test_lawful_full_unreferenced_old_artifact_is_only_advisory(full_with_real_ids, artifact):
    root, state = full_with_real_ids
    path = state / artifact
    path.write_text("old unreferenced artifact, not current Green evidence\n")
    os.utime(path, (1, 1))
    result = gate.check_gates("full", state, root)
    assert result["valid"], result["errors"]


def actual_xml(machine):
    suite = ET.Element("testsuite", tests=str(machine["total"]), failures=str(machine["failed"]),
                       errors=str(machine["errors"]), skipped=str(machine["skipped"]))
    for test_id in machine["test_ids"]:
        classname, name = test_id.rsplit(".", 1)
        ET.SubElement(suite, "testcase", classname=classname, name=name)
    return suite


@pytest.mark.parametrize("case", ["malformed", "failed", "forged-counts"])
def test_lawful_full_explicit_invalid_xml_is_rejected(full_with_real_ids, case):
    root, state = full_with_real_ids
    primary = json.loads((state / "final-tests.json").read_text())
    xml = actual_xml(primary["machine"])
    if case == "failed":
        xml.set("failures", "1")
        ET.SubElement(xml.find("testcase"), "failure", message="deliberately invalid contradictory report")
    elif case == "forged-counts":
        xml.set("tests", str(primary["machine"]["total"] + 99))
    (state / "explicit.xml").write_text("not XML" if case == "malformed" else ET.tostring(xml, encoding="unicode"))
    verification = json.loads((state / "verification.json").read_text())
    verification["green_contract_inputs"]["xml_path"] = "explicit.xml"
    (state / "verification.json").write_text(json.dumps(verification))
    result = gate.check_gates("full", state, root)
    assert not result["valid"], result


def test_lawful_full_explicit_xml_matches_actual_runner_counts_and_ids(full_with_real_ids):
    root, state = full_with_real_ids
    primary = json.loads((state / "final-tests.json").read_text())
    (state / "explicit.xml").write_text(ET.tostring(actual_xml(primary["machine"]), encoding="unicode"))
    verification = json.loads((state / "verification.json").read_text())
    verification["green_contract_inputs"]["xml_path"] = "explicit.xml"
    (state / "verification.json").write_text(json.dumps(verification))
    result = gate.check_gates("full", state, root)
    assert result["valid"], result["errors"]
