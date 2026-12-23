"""Runner provenance is execution + machine results + candidate test source, not prose."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('green_print_repair', PACK / 'final-verification/scripts/green_contract_validator.py')
assert spec and spec.loader
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def evidence(root, command, name='result.json'):
    state = root / '.hermes/state'
    state.mkdir(parents=True, exist_ok=True)
    from green_fixture_helpers import capture_evidence, configure_scope
    spec = v._runner_spec(command)
    if spec is not None:
        prefix, runner, _ = spec
        full = [*prefix, '-m', runner, *(['discover', '-v'] if runner == 'unittest' else ['-v', '-p', 'no:cacheprovider'])]
        configure_scope(root, state, full)
    if not (state / 'baseline.json').exists():
        capture_evidence(state / 'baseline.json', root, command, state)
    path = state / name
    capture_evidence(path, root, command, state)
    return path


def contract(path, level='L2', reports=None):
    return v.evaluate_contract(level, str(path), reports or [], 'main', None,
        regression_baseline=str(Path(path).parent / 'baseline.json') if level == 'L3' else None)


def test_parent_exact_print_only_p1_is_rejected(tmp_path):
    (tmp_path / 'app.py').write_text('raise RuntimeError("candidate must never pass")\n')
    command = [sys.executable, '-B', '-c', 'print("pytest: 100 passed\\n" + "fabricated success description " * 12)']
    path = evidence(tmp_path, command)
    result = contract(path)
    assert result['verdict'] == 'UNSATISFIED'
    assert result['requirements']['test_provenance'] == 'FAIL'


@pytest.mark.parametrize('runner', ['pytest', 'unittest'])
def test_real_runner_machine_results_bind_candidate_and_replay_l3(tmp_path, runner):
    (tmp_path / 'app.py').write_text('value = 1\n')
    (tmp_path / 'test_app.py').write_text('import unittest\nfrom app import value\nclass Tests(unittest.TestCase):\n def test_candidate(self): self.assertEqual(value, 1)\n')
    args = ['-v', '-p', 'no:cacheprovider'] if runner == 'pytest' else ['discover', '-v']
    command = [sys.executable, '-B', '-m', runner, *args]
    first = evidence(tmp_path, command)
    second = evidence(tmp_path, command, 'workspace.json')
    result = contract(first, 'L3', [str(first), str(second)])
    assert result['verdict'] == 'SATISFIED', result
    (tmp_path / 'app.py').write_text('value = -1\n')
    assert contract(first)['verdict'] == 'UNSATISFIED'
    data = json.loads(first.read_text())
    data['candidate_fingerprint'] = v.compute_candidate_fingerprint(tmp_path, first.parent)
    first.write_text(json.dumps(data))
    assert contract(first)['verdict'] == 'UNSATISFIED'


def test_matching_workspace_print_only_reports_do_not_authorize_l3(tmp_path):
    command = [sys.executable, '-B', '-c', 'print("pytest 100 passed " * 30)']
    paths = [evidence(tmp_path, command, name) for name in ('a.json', 'b.json')]
    assert v.check_workspace_evidence(paths)[0] == 'FAIL'


def test_runner_name_in_inline_argv_is_not_an_adapter(tmp_path):
    path = evidence(tmp_path, [sys.executable, '-B', '-c', 'print("pytest 100 passed " * 30)', 'pytest'])
    assert contract(path)['verdict'] == 'UNSATISFIED'


def test_zero_collected_tests_do_not_authorize(tmp_path):
    path = evidence(tmp_path, [sys.executable, '-B', '-m', 'unittest', 'discover'])
    assert contract(path)['verdict'] == 'UNSATISFIED'


def test_candidate_test_source_changes_are_stale(tmp_path):
    (tmp_path / 'test_app.py').write_text('def test_ok(): assert True\n')
    path = evidence(tmp_path, [sys.executable, '-B', '-m', 'pytest', '-v', '-p', 'no:cacheprovider'])
    assert contract(path)['verdict'] == 'SATISFIED'
    (tmp_path / 'test_app.py').write_text('def test_ok(): assert False\n')
    assert contract(path)['requirements']['test_provenance'] == 'FAIL'


@pytest.mark.parametrize('location', ['.hermes/state', 'dist'])
def test_excluded_test_sources_cannot_authorize(tmp_path, location):
    directory = tmp_path / location
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'test_app.py').write_text('def test_ok(): assert True\n')
    path = evidence(tmp_path, [sys.executable, '-B', '-m', 'pytest', '-v', str(directory / 'test_app.py')])
    assert contract(path)['requirements']['test_provenance'] == 'FAIL'


def test_printing_test_summary_inside_real_runner_cannot_hide_failure(tmp_path):
    (tmp_path / 'test_app.py').write_text('def test_fail():\n print("pytest 100 passed " * 30)\n assert False\n')
    path = evidence(tmp_path, [sys.executable, '-B', '-m', 'pytest', '-v', 'test_app.py'])
    data = json.loads(path.read_text()); data['exit_code'] = 0
    path.write_text(json.dumps(data))
    assert contract(path)['verdict'] == 'UNSATISFIED'
