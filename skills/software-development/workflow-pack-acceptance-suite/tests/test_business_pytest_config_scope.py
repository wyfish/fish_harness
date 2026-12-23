"""Native two-test counterexamples for effective pytest collection configuration."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from green_fixture_helpers import capture_evidence

PACK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('business_pytest_config_scope', PACK / 'final-verification/scripts/green_contract_validator.py')
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    root = tmp_path / 'candidate'; root.mkdir()
    state = root / '.hermes/state'; state.mkdir(parents=True)
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider']
    return root, state, command


def sources(root, key):
    if key == 'python_functions':
        (root / 'test_business.py').write_text('def test_ac1(): assert True\ndef test_ac2(): assert False, "accepted invariant missing"\n')
        return 'test_ac1'
    if key == 'python_classes':
        (root / 'test_business.py').write_text('class TestAC1:\n    def test_ac1(self): assert True\nclass TestAC2:\n    def test_ac2(self): assert False, "accepted invariant missing"\n')
        return 'TestAC1'
    if key in ('testpaths', 'norecursedirs'):
        for directory, outcome in [('passing', True), ('failing', False)]:
            folder = root / directory; folder.mkdir()
            (folder / f'test_business_ac{1 if outcome else 2}.py').write_text(f'def test_ac{1 if outcome else 2}(): assert {outcome}, "accepted invariant missing"\n')
        return 'passing' if key == 'testpaths' else 'failing'
    (root / 'test_ac1.py').write_text('def test_ac1(): assert True\n')
    (root / 'test_ac2.py').write_text('def test_ac2(): assert False, "accepted invariant missing"\n')
    return 'test_ac1.py'


def accepted(root, state, command):
    plan = dict(approval_state='approved', approved_by='fixture-user', implementer_id='fixture-builder', plan_revision='config-scope-r1',
                acceptance_criteria=[dict(id='AC2', text='Both accepted business assertions hold', source_ref='request.md')],
                verification_scope=dict(packages=[dict(id='app', command=command, cwd=str(root), test_root='.')],
                                        workspace=dict(command=command, cwd=str(root)), cross_package_checks=[]))
    (state / 'plan.json').write_text(json.dumps(plan))


def full_failure(root, state, command):
    record = capture_evidence(state / 'full.json', root, command, state)
    assert record['exit_code'] == 1, record
    assert record['machine']['total'] == 2, record
    assert record['machine']['passed'] == 1 and record['machine']['failed'] == 1, record
    assert record['machine']['errors'] == 0 and record['machine']['assertion_failures'] == 1, record
    return record


def cannot_promote(root, state, command):
    accepted(root, state, command)
    filtered = capture_evidence(state / 'filtered.json', root, command, state)
    assert filtered['exit_code'] == 0, filtered
    assert filtered['machine']['total'] == filtered['machine']['passed'] == 1, filtered
    result = green.evaluate_contract('L2', str(state / 'filtered.json'), [], 'main', None, candidate_root=root, state_dir=state)
    (state / 'gate.json').write_text(json.dumps(result))
    print(json.dumps(dict(probe=str(state), full_total=2, full_failed=1, filtered_total=1,
                          verdict=result['verdict'], observed_level=result['observed_level'])))
    assert result['verdict'] == 'UNSATISFIED', result
    assert result['observed_level'] not in ('L2', 'L3', 'L4'), result
    assert result['requirements']['package_scope'] == 'FAIL', result


@pytest.mark.parametrize('key', ['python_functions', 'python_files', 'python_classes', 'testpaths', 'norecursedirs'])
@pytest.mark.parametrize('form', ['separate', 'attached', 'short-equals', 'long-separate', 'long-equals'])
def test_collection_override_cannot_hide_real_failed_assertion(candidate, key, form):
    root, state, command = candidate
    value = sources(root, key)
    full_failure(root, state, command)
    setting = f'{key}={value}'
    override = {'separate': ['-o', setting], 'attached': ['-o' + setting], 'short-equals': ['-o=' + setting],
                'long-separate': ['--override-ini', setting], 'long-equals': ['--override-ini=' + setting]}[form]
    cannot_promote(root, state, command + override)


@pytest.mark.parametrize('value', ['-k test_ac1', '--ignore=test_ac2.py', '-o python_functions=test_ac1'])
@pytest.mark.parametrize('form', ['separate', 'attached', 'long-equals'])
def test_addopts_override_cannot_hide_real_failed_assertion(candidate, value, form):
    root, state, command = candidate
    sources(root, 'python_files')
    full_failure(root, state, command)
    setting = 'addopts=' + value
    override = {'separate': ['-o', setting], 'attached': ['-o' + setting], 'long-equals': ['--override-ini=' + setting]}[form]
    cannot_promote(root, state, command + override)


@pytest.mark.parametrize('value', ['-k test_ac1', '--ignore=test_ac2.py', '-o python_functions=test_ac1', '-o "addopts=-k test_ac1"'])
def test_environment_addopts_cannot_hide_real_failed_assertion(candidate, monkeypatch, value):
    root, state, command = candidate
    sources(root, 'python_files')
    full_failure(root, state, command)
    monkeypatch.setenv('PYTEST_ADDOPTS', value)
    cannot_promote(root, state, command)
    assert os.environ['PYTEST_ADDOPTS'] == value


@pytest.mark.parametrize('form', ['short-separate', 'short-attached', 'short-equals', 'long-separate', 'long-equals'])
@pytest.mark.parametrize('setting', ['python_functions = test_ac1', 'addopts = --ignore=test_ac2.py'])
def test_alternate_config_cannot_hide_real_failed_assertion(candidate, form, setting):
    root, state, command = candidate
    sources(root, 'python_files')
    config = root / 'narrow.ini'; config.write_text('[pytest]\n' + setting + '\n')
    full_failure(root, state, command)
    switch = {'short-separate': ['-c', 'narrow.ini'], 'short-attached': ['-cnarrow.ini'], 'short-equals': ['-c=narrow.ini'],
              'long-separate': ['--config-file', 'narrow.ini'], 'long-equals': ['--config-file=narrow.ini']}[form]
    cannot_promote(root, state, command + switch)


@pytest.mark.parametrize('setting', ['python_functions = test_ac1', 'addopts = -k test_ac1'])
def test_discovered_config_cannot_hide_real_failed_assertion(candidate, setting):
    root, state, command = candidate
    sources(root, 'python_files')
    full_failure(root, state, command)
    (root / 'pytest.ini').write_text('[pytest]\n' + setting + '\n')
    cannot_promote(root, state, command)


@pytest.mark.parametrize('mode', ['plain', 'overrides', 'environment', 'config', 'separator', 'sub-cwd'])
def test_full_discovery_and_benign_configuration_remain_supported(candidate, monkeypatch, mode):
    root, state, command = candidate
    cwd = root
    if mode == 'sub-cwd':
        cwd = root / 'app'; cwd.mkdir()
    (cwd / 'test_business.py').write_text('def test_ac1(): assert True\ndef test_ac2(): assert True\n')
    if mode == 'overrides':
        command += ['-o', 'log_cli=false', '-oconsole_output_style=classic', '--override-ini=log_level=INFO',
                    '-o', 'addopts=--tb=short --color=no', '--log-file', str(state / 'pytest.log'),
                    '--basetemp=' + str(state / 'temp'), '--rootdir=' + str(cwd)]
    elif mode == 'environment':
        monkeypatch.setenv('PYTEST_ADDOPTS', '-o "log_cli=false" --tb=short --color=no')
    elif mode == 'config':
        (cwd / 'output.ini').write_text('[pytest]\nlog_cli = false\naddopts = --tb=short --color=no\n')
        command += ['--config-file=output.ini']
    elif mode == 'separator':
        command += ['--', '.']
    accepted(cwd, state, command)
    record = capture_evidence(state / 'benign.json', root, command, state, cwd=cwd)
    assert record['exit_code'] == 0 and record['machine']['total'] == record['machine']['passed'] == 2, record
    result = green.evaluate_contract('L2', str(state / 'benign.json'), [], 'main', None, candidate_root=root, state_dir=state)
    assert result['verdict'] == 'SATISFIED' and result['observed_level'] == 'L2', result


def test_independent_collector_does_not_clear_inherited_environment(candidate, monkeypatch):
    root, state, command = candidate
    sources(root, 'python_files')
    monkeypatch.setenv('PYTEST_ADDOPTS', '-k test_ac1')
    ids = green._collect_scope(command, root, root, state, {})
    assert len(ids) == 1, ids
    assert all('test_ac1' in identity for _, identity in ids), ids
    assert os.environ['PYTEST_ADDOPTS'] == '-k test_ac1'
