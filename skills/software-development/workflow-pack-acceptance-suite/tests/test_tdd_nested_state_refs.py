"""Nested state refs use retained native RED/GREEN bytes, never wrapper self-signoff."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import lane_contract_validator as validator

spec = importlib.util.spec_from_file_location('nested_tdd_runner', PACK / 'final-verification/scripts/green_contract_validator.py')
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def put(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


@pytest.fixture
def nested(tmp_path):
    root = tmp_path / 'app'
    root.mkdir()
    state = tmp_path / 'external-state'
    leaf = state / 'packets' / 'repair'
    leaf.mkdir(parents=True)
    put(leaf / 'task.json', {'id': 'tiny-behavior'})
    put(leaf / 'plan.json', {'tasks': [{'id': 'tiny-behavior'}]})
    (root / 'value.py').write_text('value = 0\n')
    (root / 'test_value.py').write_text('import unittest\nfrom value import value\n\nclass ValueTest(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(value, 1)\n')
    command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-s', '.', '-p', 'test_value.py', '-v']
    source_files = ['value.py', 'test_value.py']
    red = runner.record_tdd_execution(command, root, leaf, phase='RED', source_files=source_files,
                                      task_ref='task.json', plan_ref='plan.json')
    assert red['exit_code'] == 1 and red['machine']['assertion_failures'] == 1
    assert runner.validate_tdd_lineage(leaf, red, red=True)
    (root / 'value.py').write_text('value = 1\n')
    green = runner.record_tdd_execution(command, root, leaf, phase='GREEN', source_files=source_files,
                                        task_ref='task.json', plan_ref='plan.json', red_ref='red.json')
    assert green['exit_code'] == 0 and green['machine']['passed'] == 1
    packet = {'status': 'GREEN', 'red_ref': 'red.json', 'green_ref': 'green.json', 'green_command': command}
    put(leaf / 'tdd.json', packet)
    assert validator.tdd_valid(leaf, 'standard', candidate_root=root)
    wrapper = packet | {'red_ref': 'packets/repair/red.json', 'green_ref': 'packets/repair/green.json'}
    put(state / 'tdd.json', wrapper)
    return root, state, leaf, wrapper


def test_nested_wrapper_validates_original_leaf_record_bytes(nested):
    root, state, leaf, _ = nested
    before = {name: (leaf / name).read_bytes() for name in ('red.json', 'green.json')}
    assert validator.tdd_valid(state, 'standard', candidate_root=root)
    assert before == {name: (leaf / name).read_bytes() for name in before}


def test_nested_red_entry_uses_original_leaf_output(nested):
    root, state, _, wrapper = nested
    put(state / 'tdd.json', wrapper | {'status': 'RED'})
    assert validator.tdd_valid(state, 'standard', 'implementation', candidate_root=root)


@pytest.mark.parametrize('field', ['output_ref', 'task_ref', 'plan_ref', 'source_snapshot_ref', 'red_ref'])
@pytest.mark.parametrize('escape', ['absolute', 'traversal', 'symlink'])
def test_nested_internal_refs_reject_unsafe_paths(nested, field, escape):
    root, state, leaf, _ = nested
    record_path = leaf / 'green.json'
    record = json.loads(record_path.read_text())
    original = record[field]
    if escape == 'absolute':
        record[field] = str(leaf / original)
    elif escape == 'traversal':
        record[field] = '../../packets/repair/' + original
    else:
        alias = leaf / ('alias-' + field)
        alias.symlink_to(leaf / original, target_is_directory=(field == 'source_snapshot_ref'))
        record[field] = alias.name
    put(record_path, record)
    assert not validator.tdd_valid(state, 'standard', candidate_root=root)


@pytest.mark.parametrize('escape', ['absolute', 'traversal', 'symlink', 'parent_symlink'])
def test_nested_outer_record_refs_reject_unsafe_paths(nested, escape):
    root, state, leaf, wrapper = nested
    if escape == 'absolute':
        wrapper['red_ref'] = str(leaf / 'red.json')
    elif escape == 'traversal':
        wrapper['red_ref'] = '../external-state/packets/repair/red.json'
    elif escape == 'symlink':
        (state / 'red-alias.json').symlink_to(leaf / 'red.json')
        wrapper['red_ref'] = 'red-alias.json'
    else:
        (state / 'alias').symlink_to(leaf, target_is_directory=True)
        wrapper['red_ref'] = 'alias/red.json'
    put(state / 'tdd.json', wrapper)
    assert not validator.tdd_valid(state, 'standard', candidate_root=root)


@pytest.mark.parametrize('change', ['output_hash', 'phase', 'argv', 'task', 'plan', 'test_bytes',
                                    'current_source', 'dependency', 'red_hash', 'candidate'])
def test_nested_lineage_is_not_a_blanket_exemption(nested, change):
    root, state, leaf, wrapper = nested
    path = leaf / 'green.json'
    record = json.loads(path.read_text())
    if change == 'output_hash': record['output_sha256'] = '0' * 64
    elif change == 'phase': record['phase'] = 'RED'
    elif change == 'argv': wrapper['green_command'] = [sys.executable, '-B', '-m', 'unittest', 'other_test']
    elif change == 'task': (leaf / 'task.json').write_text('{"id":"other-task"}\n')
    elif change == 'plan': (leaf / 'plan.json').write_text('{"tasks":[]}\n')
    elif change == 'test_bytes': (root / 'test_value.py').write_text((root / 'test_value.py').read_text() + '# changed\n')
    elif change == 'current_source': (root / 'value.py').write_text('value = 2\n')
    elif change == 'dependency': record['dependency_before'] = record['dependency_after'] = {}
    elif change == 'red_hash': record['red_sha256'] = '0' * 64
    else: record['candidate_root'] = str(state)
    put(path, record)
    put(state / 'tdd.json', wrapper)
    assert not validator.tdd_valid(state, 'standard', candidate_root=root)


def test_leaf_drift_is_rejected_after_valid_nested_wrapper(nested):
    root, state, leaf, _ = nested
    assert validator.tdd_valid(state, 'standard', candidate_root=root)
    (leaf / 'green.raw').write_text('Tampered execution output\n')
    assert not validator.tdd_valid(state, 'standard', candidate_root=root)
