"""Regression tests for workspace evidence in the green-contract validator."""
import importlib.util
import sys
from pathlib import Path

from green_fixture_helpers import candidate_command


VALIDATOR = Path(__file__).resolve().parents[2] / "final-verification" / "scripts" / "green_contract_validator.py"
spec = importlib.util.spec_from_file_location("green_contract_validator", VALIDATOR)
validator = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(validator)


def _test_evidence(path: Path) -> None:
    import json
    from green_fixture_helpers import capture_runner
    root = path.parent if path.parent.name != "state" else path.parent.parent.parent
    state = root / ".hermes/state"
    state.mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("value = 1\n")
    candidate_command(root)
    command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-v']
    from green_fixture_helpers import configure_scope
    configure_scope(root, state, command)
    result, machine = capture_runner(command, root, state)
    path.write_text(json.dumps(dict(command=command, cwd=str(root), state_dir=str(state),
        exit_code=result.returncode, output=result.stdout+result.stderr, machine=machine,
        candidate_fingerprint=validator.compute_candidate_fingerprint(root,state),
        dependency_context=validator.dependency_context(),
        fingerprint_version=validator.FINGERPRINT_VERSION,
        output_normalization="runner-elapsed-v1")))


def test_workspace_evidence_accepts_one_valid_report(tmp_path: Path) -> None:
    first = tmp_path / ".hermes/state/global.json"
    second = tmp_path / ".hermes/state/portable.json"
    _test_evidence(first)
    _test_evidence(second)
    assert validator.check_workspace_evidence([str(first)])[0] == "PASS"
    assert validator.check_workspace_evidence([str(first), str(second)])[0] == "PASS"


def test_workspace_evidence_rejects_arbitrary_prose_and_mixed_candidates(tmp_path: Path) -> None:
    first = tmp_path / ".hermes/state/first.json"
    second = tmp_path / ".hermes/state/second.json"
    first.parent.mkdir(parents=True, exist_ok=True)
    first.write_text("all tests passed successfully")
    _test_evidence(second)
    assert validator.check_workspace_evidence([str(first), str(second)])[0] == "FAIL"
    _test_evidence(first)
    import json
    data = json.loads(second.read_text())
    data["candidate_fingerprint"] = "other-candidate"
    second.write_text(json.dumps(data))
    assert validator.check_workspace_evidence([str(first), str(second)])[0] == "FAIL"


def test_test_provenance_rejects_arbitrary_prose(tmp_path: Path) -> None:
    prose = tmp_path / ".hermes/state/result.txt"
    prose.parent.mkdir(parents=True, exist_ok=True)
    prose.write_text("pytest passed all tests successfully")
    assert validator.check_test_provenance(str(prose))[0] == "FAIL"


def test_test_provenance_accepts_structured_success(tmp_path: Path) -> None:
    evidence = tmp_path / ".hermes/state/result.json"
    _test_evidence(evidence)
    assert validator.check_test_provenance(str(evidence))[0] == "PASS"


def test_explicit_runner_elapsed_normalization_and_tamper_rejection(tmp_path):
    import json
    import re
    evidence = tmp_path / ".hermes/state/result.json"
    _test_evidence(evidence)
    data = json.loads(evidence.read_text())
    data["output"] = re.sub(r"Ran 3 tests in [0-9.]+s", "Ran 3 tests in 12.345s", data["output"])
    evidence.write_text(json.dumps(data))
    assert validator.check_test_provenance(str(evidence))[0] == "PASS"
    data["tests_total"] = data["machine"]["total"] + 1
    evidence.write_text(json.dumps(data))
    assert validator.check_test_provenance(str(evidence))[0] == "FAIL"
    data["tests_total"] = data["machine"]["total"]
    data["machine"]["test_results"][data["machine"]["test_ids"][0]] = "failed"
    evidence.write_text(json.dumps(data))
    assert validator.check_test_provenance(str(evidence))[0] == "FAIL"


def test_elapsed_normalization_is_opt_in_and_preserves_other_output():
    captured = "test_a ... ok\nRan 1 test in 0.001s\nOK\n"
    replayed = captured.replace("0.001s", "0.123s")
    assert not validator.outputs_match(captured, replayed)
    assert validator.outputs_match(captured, replayed, "runner-elapsed-v1")
    assert not validator.outputs_match(captured, replayed.replace("test_a", "test_b"), "runner-elapsed-v1")
    assert not validator.outputs_match(captured, replayed, "unknown")
    a = "================ 3 passed in 0.12s ================\n"
    b = a.replace("0.12s", "9.87s")
    assert validator.outputs_match(a, b, "runner-elapsed-v1")
    assert not validator.outputs_match(a, b.replace("3 passed", "2 passed"), "runner-elapsed-v1")


def test_environment_digest_avoids_process_and_provider_secrets(monkeypatch):
    import subprocess
    monkeypatch.setattr(validator.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("hidden subprocess")))
    before = validator.environment_digest()
    monkeypatch.setenv("OPENAI_API_KEY", "not-an-artifact-input")
    assert validator.environment_digest() == before
    monkeypatch.setenv("PYTHONPATH", "changed-execution-context")
    assert validator.environment_digest() != before


def test_explicit_tool_guard_failures_and_workspace_binding(tmp_path, monkeypatch):
    import subprocess
    guard = tmp_path / "guard.py"
    guard.write_text("# guard fixture")
    seen = []
    def run(argv, **kwargs):
        seen.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "Tool guard: valid signed lane event", "")
    monkeypatch.setattr(validator.subprocess, "run", run)
    assert validator.check_tool_guard(str(guard), tmp_path)[0] == "PASS"
    assert seen[0][1]["cwd"] == tmp_path.resolve()
    assert validator.check_tool_guard(str(tmp_path / "missing"), tmp_path)[0] == "FAIL"
    monkeypatch.setattr(validator.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess([], 1, "AUTHORIZED", ""))
    assert validator.check_tool_guard(str(guard), tmp_path)[0] == "FAIL"
    monkeypatch.setattr(validator.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("blocked")))
    assert validator.check_tool_guard(str(guard), tmp_path)[0] == "FAIL"


def test_normalized_replay_does_not_hide_real_test_failure(tmp_path):
    evidence = tmp_path / ".hermes/state/result.json"
    _test_evidence(evidence)
    # Same command, changed candidate, updated fingerprint: failure must still
    # be detected by actually executing unittest, not only comparing hashes.
    import json
    (tmp_path / "app.py").write_text("value = -1\n")
    data = json.loads(evidence.read_text())
    data["candidate_fingerprint"] = validator.compute_candidate_fingerprint(tmp_path, evidence.parent)
    evidence.write_text(json.dumps(data))
    status, detail = validator.check_test_provenance(str(evidence))
    assert status == "FAIL"
    assert "replay exited" in detail


def test_fast_l0_l1_and_explicit_guard_fail_closed(tmp_path):
    evidence = tmp_path / ".hermes/state/result.json"
    _test_evidence(evidence)
    for level in ("L0", "L1"):
        result = validator.evaluate_contract(level, str(evidence), [], "main", None, fast_lane=True)
        assert result["verdict"] == "SATISFIED"
        blocked = validator.evaluate_contract(level, str(evidence), [], "main", None, fast_lane=True,
                                             tool_guard_path=str(tmp_path / "missing"))
        assert blocked["verdict"] == "UNSATISFIED"
        assert "tool_guard" in blocked["missing"]
    deeper = validator.evaluate_contract("L3", str(evidence), [], "main", None, fast_lane=True)
    assert deeper["verdict"] == "UNSATISFIED"


def test_xml_alone_help_does_not_claim_provenance():
    result = validator.evaluate_contract("L1", None, [], "main", None, xml_path="counts.xml")
    assert result["verdict"] == "UNSATISFIED"
    suggestions = "\n".join(result["fix_suggestions"])
    assert "not command/candidate provenance" in suggestions
    assert "Or: Use --xml" not in suggestions

