"""A2 context corruption: real authorization/execution, no last-wins parsing."""
from pathlib import Path
import re
import sys

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import gate_enforcer as gate
import lane_contract_validator as lane
import gate_compliance as compliance
from test_contract_optimization import put, executed_record
from test_route_contract_enforcement import TEST_GUARD_SECRET, _lane_event

DIFF = {'status': 'KNOWN', 'files': 0, 'lines': 0, 'files_list': [], 'binary_files': []}
CORRUPT = [
    pytest.param('route: fast\nmode normal\n', id='missing-colon'),
    pytest.param('route: fast\nmode: normal\nmode: ultra\n', id='duplicate-mode'),
    pytest.param('[mode, normal]\n', id='nonmapping'),
    pytest.param('route: fast\nmode: ultra\nproject:\n  name: first\n  name: second\n', id='nested-duplicate'),
    pytest.param('route: fast\nmode: [ultra\n', id='broken-yaml'),
    pytest.param('route: fast\nmode: ultra\nproject: [{name: first, name: second}]\n', id='sequence-nested-duplicate'),
    pytest.param('route: fast\nmode: normal\n"mode": ultra\n', id='quoted-duplicate'),
    pytest.param('', id='empty-present'),
    pytest.param('# only a comment\n', id='comment-only-present'),
    pytest.param('route: fast\n---\nmode: ultra\n', id='multiple-documents'),
    pytest.param('route: [fast]\nmode: ultra\n', id='invalid-route-type'),
]


def fixture_state(tmp_path, monkeypatch, context, mode='ultra', level='L0'):
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    _lane_event('fast', tmp_path)
    if context is not None:
        put(state, 'context.yaml', context)
    fingerprint = gate.compute_candidate_fingerprint(tmp_path, state)
    executed_record(state, fingerprint)
    put(state, 'fast-verification.json', {
        'mode': mode, 'observed_level': level, 'verdict': 'SATISFIED',
        'candidate_fingerprint': fingerprint, 'execution_ref': 'automated/runtime.json',
    })
    return state


@pytest.mark.parametrize('context', CORRUPT)
def test_corrupt_context_three_interfaces(tmp_path, monkeypatch, context):
    state = fixture_state(tmp_path, monkeypatch, context)
    reports = [gate.check_gates('fast', state, tmp_path),
               lane.validate_lane('fast', state, DIFF, stage='exit'),
               compliance.report_compliance('fast', state)]
    assert [reports[0]['valid'], reports[1]['valid'], reports[2]['compliant']] == [False] * 3
    for report in reports:
        assert any('context.yaml' in error for error in report['errors']), report
    assert gate.check_gates(state_dir=state, candidate_root=tmp_path)['valid'] is False


@pytest.mark.parametrize('route', sorted(gate.ROUTES))
def test_corrupt_context_rejected_at_every_route_entry(tmp_path, route):
    put(tmp_path, 'context.yaml', 'project:\n  name: one\n  name: two\n')
    result = lane.validate_lane(route, tmp_path, DIFF, stage='classification')
    assert not result['valid']
    assert any('context.yaml' in error for error in result['errors'])
    result = gate.check_gates(route, tmp_path, tmp_path)
    assert not result['valid']
    assert any('context.yaml' in error for error in result['errors'])
    result = compliance.report_compliance(route, tmp_path)
    assert not result['compliant']
    assert any('context.yaml' in error for error in result['errors'])


@pytest.mark.parametrize('mode,level', [('normal', 'L1'), ('ultra', 'L0')])
@pytest.mark.parametrize('template_index', [0, 1, 2, 3])
def test_current_context_templates_preserved(tmp_path, monkeypatch, mode, level, template_index):
    from route_contracts import read_context
    template = (PACK / 'project-bootstrap/templates/project-context-template.yaml').read_text()
    body = re.findall(r'```yaml\n(.*?)(?:```|\Z)', template, re.S)[template_index]
    context = f'route: "fast" # dispatch\nmode: \'{mode}\' # selected\n' + body
    state = fixture_state(tmp_path, monkeypatch, context, mode, level)
    data, error = read_context(state / 'context.yaml')
    assert error is None
    assert isinstance(data['project'], dict)
    assert isinstance(data['constraints'], list)
    assert isinstance(data['context_rules']['tasks'], list)
    assert data['route'] == 'fast' and data['mode'] == mode
    assert gate.check_gates('fast', state, tmp_path)['valid']
    assert lane.validate_lane('fast', state, DIFF, stage='exit')['valid']
    assert compliance.report_compliance('fast', state)['compliant']


@pytest.mark.parametrize('mode,level', [('normal', 'L1'), ('ultra', 'L0')])
def test_no_context_legacy_compatibility(tmp_path, monkeypatch, mode, level):
    state = fixture_state(tmp_path, monkeypatch, None, mode, level)
    assert gate.check_gates('fast', state, tmp_path)['valid']
    assert lane.validate_lane('fast', state, DIFF, stage='exit')['valid']
    assert compliance.report_compliance('fast', state)['compliant']


def test_read_context_preserves_quotes_comments_types(tmp_path):
    from route_contracts import read_context
    put(tmp_path, 'context.yaml', 'route: fast\nmode: "normal" # comment\nproject:\n  name: "a: b # literal"\n  description: \'It\'\'s quoted\'\nmobile:\n  tablet_support: true\n  android_min_api: 26\n')
    data, error = read_context(tmp_path / 'context.yaml')
    assert error is None
    assert data['project'] == {'name': 'a: b # literal', 'description': "It's quoted"}
    assert data['mobile'] == {'tablet_support': True, 'android_min_api': 26}


def test_unreadable_context_is_not_absent(tmp_path):
    from route_contracts import read_context
    path = tmp_path / 'context.yaml'
    assert read_context(path) == ({}, None)
    path.mkdir()
    data, error = read_context(path)
    assert data == {} and error and 'context.yaml' in error
    path.rmdir()
    path.write_bytes(b'\xff')
    data, error = read_context(path)
    assert data == {} and error and 'context.yaml' in error
    path.unlink()
    path.symlink_to(tmp_path / 'missing.yaml')
    data, error = read_context(path)
    assert data == {} and error and 'context.yaml' in error


def test_context_error_does_not_echo_sensitive_values(tmp_path):
    from route_contracts import read_context
    put(tmp_path, 'context.yaml', 'project:\n  token: sensitive-value-one\n  token: sensitive-value-two\n')
    _, error = read_context(tmp_path / 'context.yaml')
    assert error and 'sensitive-value' not in error
