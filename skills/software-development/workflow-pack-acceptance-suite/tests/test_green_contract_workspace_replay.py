"""Workspace-level green evidence must also be replayed."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
VALIDATOR = PACK / "final-verification/scripts/green_contract_validator.py"
spec = importlib.util.spec_from_file_location("green_contract_validator_workspace", VALIDATOR)
assert spec is not None and spec.loader is not None
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def _report(path: Path, command=None, output=None) -> None:
    from test_green_contract_validator import _test_evidence
    _test_evidence(path)
    data = json.loads(path.read_text())
    if command is not None:
        data["command"] = command
    if output is not None:
        data["output"] = output
    path.write_text(json.dumps(data))


def test_workspace_evidence_rejects_successful_non_test_commands(tmp_path: Path) -> None:
    paths = [tmp_path / ".hermes/state/one.json", tmp_path / ".hermes/state/two.json"]
    for path in paths:
        _report(path, [sys.executable, "-c", "print('hello')"], "workspace tests passed\n")
    assert validator.check_workspace_evidence([str(path) for path in paths])[0] == "FAIL"


def test_workspace_evidence_with_non_string_argv_fails_closed(tmp_path: Path) -> None:
    paths = [tmp_path / ".hermes/state/one.json", tmp_path / ".hermes/state/two.json"]
    for path in paths:
        _report(path, [sys.executable, 1])
    status, detail = validator.check_workspace_evidence(paths)
    assert status == "FAIL"
    assert "argv" in detail


def test_workspace_evidence_replays_each_report(tmp_path: Path) -> None:
    paths = [tmp_path / ".hermes/state/one.json", tmp_path / ".hermes/state/two.json"]
    for path in paths:
        _report(path)
    assert validator.check_workspace_evidence([str(path) for path in paths])[0] == "PASS"


def test_duplicate_workspace_report_only_proves_provenance(tmp_path):
    report = tmp_path / ".hermes/state/one.json"
    _report(report)
    status, detail = validator.check_workspace_evidence([report, report])
    assert status == "PASS"
    assert "provenance" in detail


def test_workspace_elapsed_normalization_still_rejects_output_tamper(tmp_path):
    import re
    paths = [tmp_path / ".hermes/state/one.json", tmp_path / ".hermes/state/two.json"]
    for path in paths:
        _report(path)
        data = json.loads(path.read_text())
        data["output"] = re.sub(r"Ran 3 tests in [0-9.]+s", "Ran 3 tests in 9.999s", data["output"])
        path.write_text(json.dumps(data))
    assert validator.check_workspace_evidence(paths)[0] == "PASS"
    data = json.loads(paths[1].read_text())
    old_id = data["machine"]["test_ids"][0]
    changed_id = old_id + "_different_test"
    data["machine"]["test_ids"][0] = changed_id
    data["machine"]["test_results"][changed_id] = data["machine"]["test_results"].pop(old_id)
    paths[1].write_text(json.dumps(data))
    assert validator.check_workspace_evidence(paths)[0] == "FAIL"
