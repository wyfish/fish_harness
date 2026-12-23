"""A3: semantic redaction and explicit duplicates before SafeLoader merges."""
import json
import secrets
from pathlib import Path

import pytest
import yaml

from test_context_corruption_repair import fixture_state, DIFF
import gate_enforcer as gate
import lane_contract_validator as lane
import gate_compliance as compliance
from route_contracts import read_context


def no_echo(value, report):
    # Boolean-only assertion: never give pytest the private value or report.
    safe = value not in json.dumps(report)
    assert safe


@pytest.mark.parametrize('source', ['explicit', 'plan', 'context', 'verification'])
@pytest.mark.parametrize('shape', ['string', 'list', 'mapping'])
def test_invalid_fast_mode_redacted(tmp_path, monkeypatch, source, shape):
    private = secrets.token_hex(24)
    value = private if shape == 'string' else [private] if shape == 'list' else {'token': private}
    original_json = gate._read_json
    monkeypatch.setattr(gate, 'read_context', lambda path: ({'mode': value} if source == 'context' else {}, None))
    monkeypatch.setattr(lane, 'read_context', gate.read_context)
    def reader(path):
        if path.name == ('plan.json' if source == 'plan' else 'fast-verification.json' if source == 'verification' else ''):
            return {'mode': value}, None
        return original_json(path)
    monkeypatch.setattr(gate, '_read_json', reader)
    explicit = value if source == 'explicit' else None
    reports = [gate.resolve_fast_mode(tmp_path, explicit, include_verification=True),
               gate.check_gates('fast', tmp_path, tmp_path, mode=explicit),
               lane.validate_lane('fast', tmp_path, DIFF, stage='exit', mode=explicit)]
    if source != 'explicit':
        reports.append(compliance.report_compliance('fast', tmp_path))
    for report in reports:
        no_echo(private, report)
    assert reports[0][1]
    assert any(source in error and 'normal or ultra' in error for error in reports[0][1])


@pytest.mark.parametrize('route', sorted(set(gate.ROUTES) - {'fast'}))
@pytest.mark.parametrize('source', ['explicit', 'plan'])
def test_other_lane_invalid_modes_redacted(tmp_path, monkeypatch, route, source):
    private = secrets.token_hex(24)
    monkeypatch.setattr(lane, '_json', lambda path: {'mode': private} if source == 'plan' else {})
    report = lane.validate_lane(route, tmp_path, DIFF, mode=private if source == 'explicit' else None)
    no_echo(private, report)
    assert not report['valid']
    assert any(source in error and 'expected' in error for error in report['errors'])


@pytest.mark.parametrize('boundary', ['unknown-route', 'unknown-lane', 'unknown-stage', 'context-route', 'severity'])
def test_context_and_route_error_boundaries(tmp_path, monkeypatch, boundary):
    private = secrets.token_hex(24)
    monkeypatch.setattr(gate, 'read_context', lambda path: ({'route': private} if boundary == 'context-route' else {}, None))
    monkeypatch.setattr(lane, 'read_context', lambda path: ({'incident_id': 'incident', 'incident_severity': private}, None))
    if boundary == 'unknown-route':
        report = gate.check_gates(private, tmp_path, tmp_path)
    elif boundary == 'unknown-lane':
        report = lane.validate_lane(private, tmp_path, DIFF)
    elif boundary == 'unknown-stage':
        report = lane.validate_lane('full', tmp_path, DIFF, stage=private)
    elif boundary == 'context-route':
        report = gate.check_gates(state_dir=tmp_path, candidate_root=tmp_path)
    else:
        report = lane.validate_lane('hotfix', tmp_path, DIFF)
    no_echo(private, report)
    assert not report['valid']


@pytest.mark.parametrize('value', [None, True, False, 0, 1, '', [], {}])
def test_nonstring_and_empty_declared_modes_fail_closed(tmp_path, monkeypatch, value):
    monkeypatch.setattr(gate, 'read_context', lambda path: ({'mode': value}, None))
    monkeypatch.setattr(lane, 'read_context', gate.read_context)
    selected, errors = gate.resolve_fast_mode(tmp_path)
    assert selected == 'normal' and errors
    assert not lane.validate_lane('fast', tmp_path, DIFF)['valid']
    monkeypatch.setattr(lane, '_json', lambda path: {'mode': value})
    report = lane.validate_lane('full', tmp_path, DIFF)
    assert not report['valid']
    assert report['mode'] is None


@pytest.mark.parametrize('mode', ['normal', 'ultra'])
def test_registered_but_wrong_lane_mode_error_uses_source_and_enum(tmp_path, mode):
    report = lane.validate_lane('full', tmp_path, DIFF, mode=mode)
    assert not report['valid']
    assert any('explicit' in error and 'expected' in error for error in report['errors'])


MERGES = [
    pytest.param('base: &b {name: default, enabled: true}\nproject: {<<: *b, name: custom}\n', id='explicit-override-after'),
    pytest.param('base: &b {name: default, enabled: true}\nproject: {name: custom, <<: *b}\n', id='explicit-override-before'),
    pytest.param('first: &a {name: first, one: 1}\nsecond: &b {name: second, two: 2}\nproject: {<<: [*a, *b]}\n', id='first-sequence-source-wins'),
    pytest.param('first: &a {name: first}\nsecond: &b {name: second}\nproject: {<<: [*b, *a], name: explicit}\n', id='sequence-explicit-wins'),
    pytest.param('base: &a {name: base}\nchild: &b {<<: *a, name: child}\nproject: {<<: *b, enabled: true}\n', id='nested-inheritance'),
    pytest.param('base: &b {enabled: true}\nproject: {<<: *b, name: custom}\ncopy: *b\n', id='alias-and-disjoint'),
    pytest.param('defaults: &b {route: fast, mode: normal}\n<<: *b\nmode: ultra\n', id='root-mode-override'),
]


@pytest.mark.parametrize('body', MERGES)
@pytest.mark.parametrize('mode,level', [('normal', 'L1'), ('ultra', 'L0')])
def test_safe_loader_merge_semantics_three_interfaces(tmp_path, monkeypatch, body, mode, level):
    # Root merge case has its own declarations; exercise both modes explicitly.
    context = body.replace('mode: ultra', 'mode: ' + mode) if body.startswith('defaults:') else f'route: fast\nmode: {mode}\n' + body
    state = fixture_state(tmp_path, monkeypatch, context, mode, level)
    data, error = read_context(state / 'context.yaml')
    assert error is None
    assert data == yaml.safe_load(context)
    assert gate.check_gates('fast', state, tmp_path)['valid']
    assert lane.validate_lane('fast', state, DIFF, stage='exit')['valid']
    assert compliance.report_compliance('fast', state)['compliant']


DUPLICATES = [
    pytest.param('mode: normal\nmode: ultra\n', id='root'),
    pytest.param('project: {name: one, name: two}\n', id='nested'),
    pytest.param('project: [{name: one, name: two}]\n', id='sequence-nested'),
    pytest.param('base: &b {name: one, name: two}\nproject: {<<: *b}\n', id='duplicate-in-merge-source'),
    pytest.param('base: &b {name: one}\nproject: {<<: *b, name: two, name: three}\n', id='explicit-duplicate-with-merge'),
    pytest.param('a: &a {name: one}\nb: &b {name: two}\nproject: {<<: *a, <<: *b}\n', id='duplicate-merge-key'),
    pytest.param('a: &a {name: one}\nb: &b {name: two}\n<<: *a\n<<: *b\n', id='root-duplicate-merge-key'),
    pytest.param('base: &b {name: one, "name": two}\nproject: *b\n', id='aliased-duplicate'),
    pytest.param('project: {true: one, 1: two}\n', id='equivalent-constructed-key'),
]


@pytest.mark.parametrize('body', DUPLICATES)
def test_explicit_duplicates_rejected_three_interfaces(tmp_path, monkeypatch, body):
    state = fixture_state(tmp_path, monkeypatch, 'route: fast\n' + body)
    data, error = read_context(state / 'context.yaml')
    assert data == {} and error
    assert not gate.check_gates('fast', state, tmp_path)['valid']
    assert not lane.validate_lane('fast', state, DIFF, stage='exit')['valid']
    assert not compliance.report_compliance('fast', state)['compliant']


@pytest.mark.parametrize('mode,level,valid', [('normal', 'L0', False), ('normal', 'L1', True), ('ultra', 'L0', True)])
def test_merge_mode_does_not_lower_level(tmp_path, monkeypatch, mode, level, valid):
    context = 'defaults: &b {route: fast, mode: ultra}\n<<: *b\nmode: ' + mode + '\n'
    state = fixture_state(tmp_path, monkeypatch, context, mode, level)
    assert gate.check_gates('fast', state, tmp_path)['valid'] is valid
    assert lane.validate_lane('fast', state, DIFF, stage='exit')['valid'] is valid
    assert compliance.report_compliance('fast', state)['compliant'] is valid
