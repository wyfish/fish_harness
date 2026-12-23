"""Actual API probes for special runner outcomes, separate from immutable r2."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('business_special_green', ROOT / 'final-verification/scripts/green_contract_validator.py')
assert spec and spec.loader
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


@pytest.fixture
def runner_root(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    return tmp_path, state


def run_pytest(root, state, source):
    (root / 'test_cases.py').write_text(source)
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', 'test_cases.py']
    return green._replay_runner(command, root, state, expected_red=True)


def test_actual_parametrized_nodeids_are_retained(runner_root):
    root, state = runner_root
    run, machine = run_pytest(root, state, "import pytest\n@pytest.mark.parametrize('value', [1, 2])\ndef test_value(value): assert value > 0\n")
    assert run.returncode == 0
    assert machine is not None
    assert machine.get('test_ids') == ['test_cases.py::test_value[1]', 'test_cases.py::test_value[2]']
    assert machine.get('test_results') == {test_id: 'passed' for test_id in machine['test_ids']}


@pytest.mark.parametrize('kind', ['skip', 'xfail'])
def test_skip_and_xfail_keep_ids_without_successful_coverage(runner_root, kind):
    root, state = runner_root
    condition = "pytest.skip('not executed')" if kind == 'skip' else "pytest.xfail('expected failure')"
    run, machine = run_pytest(root, state, "import pytest\ndef test_pass(): assert 1 == 1\ndef test_not_success(): " + condition + '\n')
    assert run.returncode == 0 and machine is not None
    assert (machine['total'], machine['passed'], machine['skipped']) == (2, 1, 1)
    assert machine.get('test_results', {}).get('test_cases.py::test_not_success') == ('skipped' if kind == 'skip' else 'xfailed')


@pytest.mark.parametrize('when', ['setup', 'teardown'])
def test_setup_and_teardown_error_outcomes_are_real_and_self_consistent(runner_root, when):
    root, state = runner_root
    body = "raise RuntimeError('real setup error')" if when == 'setup' else "yield\n    raise RuntimeError('real teardown error')"
    source = "import pytest\n@pytest.fixture\ndef resource():\n    " + body + "\ndef test_case(resource): assert True\n"
    run, machine = run_pytest(root, state, source)
    assert run.returncode == 1
    assert machine is not None
    assert (machine['total'], machine['passed'], machine['errors']) == (1, 0, 1)
    assert machine.get('test_results') == {'test_cases.py::test_case': 'error'}


@pytest.mark.parametrize('failed', [False, True])
def test_unittest_subtest_result_propagates_at_parent_testcase(runner_root, failed):
    root, state = runner_root
    source = "import unittest\nclass Cases(unittest.TestCase):\n    def test_parent(self):\n        with self.subTest(value=1): self.assertEqual(1, " + ('2' if failed else '1') + ")\n"
    (root / 'test_unit.py').write_text(source)
    run, machine = green._replay_runner([sys.executable, '-B', '-m', 'unittest', '-q', 'test_unit'], root, state, expected_red=True)
    assert run.returncode == int(failed) and machine is not None
    assert machine['total'] == 1 and machine.get('test_ids') == ['test_unit.Cases.test_parent']
    assert machine.get('test_results') == {'test_unit.Cases.test_parent': 'failed' if failed else 'passed'}
    assert machine['failed'] == int(failed) and machine['passed'] == int(not failed)


def test_duplicate_unittest_id_fails_closed_without_set_dedup(runner_root):
    root, state = runner_root
    (root / 'test_unit.py').write_text("import unittest\nclass Cases(unittest.TestCase):\n    def test_parent(self): self.assertTrue(True)\n")
    run, machine = green._replay_runner([sys.executable, '-B', '-m', 'unittest', '-q', 'test_unit.Cases.test_parent', 'test_unit.Cases.test_parent'], root, state)
    assert run.returncode == 0
    assert machine is None
