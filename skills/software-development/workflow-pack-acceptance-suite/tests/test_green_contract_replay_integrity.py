"""Green-contract replay must validate the replayed result, not stale claimed output."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
VALIDATOR = PACK / "final-verification/scripts/green_contract_validator.py"


def _run(tmp_path: Path, command: list[str], claimed_output: str) -> subprocess.CompletedProcess:
    evidence = tmp_path / "evidence.json"
    evidence.write_text(json.dumps({
        "command": command,
        "cwd": str(tmp_path),
        "exit_code": 0,
        "output": claimed_output,
        "candidate_fingerprint": "candidate-1",
    }))
    return subprocess.run(
        [sys.executable, str(VALIDATOR), "--required", "L2", "--test-output", str(evidence)],
        text=True,
        capture_output=True,
        check=False,
    )


def load_green():
    import importlib.util
    spec = importlib.util.spec_from_file_location("lineage_green", VALIDATOR)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tdd_runner_preserves_historical_red_and_current_green(tmp_path):
    green = load_green()
    root = tmp_path / "app"
    state = tmp_path / "evidence"
    root.mkdir(); state.mkdir()
    (root / "value.py").write_text("value = 0\n")
    (root / "test_value.py").write_text("from value import value\ndef test_value():\n    assert value == 1\n")
    (state / "task.json").write_text(json.dumps({"id": "T1", "files": ["value.py", "test_value.py"]}))
    (state / "plan.json").write_text(json.dumps({"tasks": [{"id": "T1"}]}))
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_value.py"]
    red = green.record_tdd_execution(command, root, state, phase="RED", source_files=["value.py", "test_value.py"], task_ref="task.json", plan_ref="plan.json")
    assert red["exit_code"] == 1 and red["machine"]["failed"] == 1
    assert green.validate_tdd_lineage(state, red, red=True)
    (root / "value.py").write_text("value = 1\n")
    passed = green.record_tdd_execution(command, root, state, phase="GREEN", source_files=["value.py", "test_value.py"], task_ref="task.json", plan_ref="plan.json", red_ref="red.json")
    assert passed["exit_code"] == 0
    assert red["source_before"] != passed["source_before"]
    assert green.validate_tdd_lineage(state, passed)
    (root / "value.py").write_text("value = 2\n")
    assert not green.validate_tdd_lineage(state, passed)


def test_tdd_runner_rejects_collection_failure_as_red(tmp_path):
    green = load_green()
    root = tmp_path / "app"; root.mkdir()
    state = tmp_path / "evidence"; state.mkdir()
    (root / "test_invalid.py").write_text("this is invalid Python !\n")
    (state / "task.json").write_text('{"id":"T1"}')
    (state / "plan.json").write_text('{"tasks":[{"id":"T1"}]}')
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_invalid.py"]
    record = green.record_tdd_execution(command, root, state, phase="RED", source_files=["test_invalid.py"], task_ref="task.json", plan_ref="plan.json")
    assert not green.validate_tdd_lineage(state, record, red=True)


@pytest.mark.parametrize('mutation', ['missing-source', 'snapshot', 'task', 'plan', 'test', 'argv', 'during', 'green-after'])
def test_tdd_lineage_rejects_changed_origin_or_execution(tmp_path, mutation):
    green = load_green()
    root = tmp_path / 'app'; root.mkdir()
    state = tmp_path / 'evidence'; state.mkdir()
    (root / 'value.py').write_text('value = 0\n')
    test = root / 'test_value.py'
    test.write_text('from value import value\ndef test_value():\n    assert value == 1\n')
    (state / 'task.json').write_text('{"id":"T1"}')
    (state / 'plan.json').write_text('{"tasks":[{"id":"T1"}]}')
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'test_value.py']
    red = green.record_tdd_execution(command, root, state, phase='RED', source_files=['value.py', 'test_value.py'], task_ref='task.json', plan_ref='plan.json')
    (root / 'value.py').write_text('value = 1\n')
    if mutation == 'test':
        test.write_text(test.read_text() + '# changed test bytes\n')
    if mutation == 'during':
        test.write_text('from pathlib import Path\ndef test_value():\n    Path("value.py").write_text("value = 2\\n")\n    assert True\n')
    passed = green.record_tdd_execution(command, root, state, phase='GREEN', source_files=['value.py', 'test_value.py'], task_ref='task.json', plan_ref='plan.json', red_ref='red.json')
    if mutation == 'missing-source':
        del passed['source_before']
    elif mutation == 'snapshot':
        (state / 'red-source/value.py').write_text('tampered\n')
    elif mutation == 'task':
        (state / 'task.json').write_text('{"id":"T2"}')
    elif mutation == 'plan':
        (state / 'plan.json').write_text('{"tasks":[{"id":"T2"}]}')
    elif mutation == 'argv':
        passed['command'] = command + ['-x']
    elif mutation == 'green-after':
        (root / 'value.py').write_text('value = 2\n')
    assert not green.validate_tdd_lineage(state, passed)


def test_unittest_assertion_failure_is_expected_red(tmp_path):
    green = load_green()
    root = tmp_path / 'app'; root.mkdir()
    state = tmp_path / 'evidence'; state.mkdir()
    (state / 'task.json').write_text('{"id":"T1"}')
    (state / 'plan.json').write_text('{"tasks":[{"id":"T1"}]}')
    (root / 'test_unit.py').write_text('import unittest\nclass TestBehavior(unittest.TestCase):\n    def test_behavior(self):\n        self.assertEqual(0, 1)\n')
    command = [sys.executable, '-B', '-m', 'unittest', '-q', 'test_unit']
    record = green.record_tdd_execution(command, root, state, phase='RED', source_files=['test_unit.py'], task_ref='task.json', plan_ref='plan.json')
    assert green.validate_tdd_lineage(state, record, red=True)


def test_task_plan_drift_during_red_is_invalid(tmp_path):
    green = load_green()
    root = tmp_path / 'app'; root.mkdir()
    state = tmp_path / 'evidence'; state.mkdir()
    (state / 'task.json').write_text('{"id":"T1"}')
    (state / 'plan.json').write_text('{"tasks":[{"id":"T1"}]}')
    (root / 'test_plan.py').write_text('from pathlib import Path\ndef test_behavior():\n    Path(' + repr(str(state / 'plan.json')) + ').write_text(\'{"tasks":[{"id":"T1"}],"revision":2}\')\n    assert 0 == 1\n')
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'test_plan.py']
    record = green.record_tdd_execution(command, root, state, phase='RED', source_files=['test_plan.py'], task_ref='task.json', plan_ref='plan.json')
    assert not green.validate_tdd_lineage(state, record, red=True)


def test_successful_non_test_command_cannot_borrow_claimed_pytest_output(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        [sys.executable, "-c", "print('hello world')"],
        "pytest passed successfully\n" * 20,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["verdict"] == "UNSATISFIED"


def test_replayed_output_must_match_claimed_output(tmp_path: Path) -> None:
    result = _run(
        tmp_path,
        [sys.executable, "-c", "print('pytest: 1 passed')"],
        "pytest: 99 passed\n" * 20,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["verdict"] == "UNSATISFIED"
