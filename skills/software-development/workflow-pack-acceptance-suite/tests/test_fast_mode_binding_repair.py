"""Fast mode binding regressions using signed authorization and real execution."""
from pathlib import Path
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

@pytest.mark.parametrize('plan_mode,context_mode,verify_mode,level,expected', [
    ('normal', None, 'ultra', 'L0', False),
    ('normal', None, 'ultra', 'L1', False),
    ('normal', None, 'normal', 'L0', False),
    ('normal', None, 'normal', 'L1', True),
    ('ultra', None, 'ultra', 'L0', True),
    ('ultra', None, 'normal', 'L1', False),
    (None, 'normal', 'ultra', 'L0', False),
    (None, 'normal', 'normal', 'L1', True),
    (None, 'ultra', 'ultra', 'L0', True),
    ('normal', 'ultra', 'ultra', 'L0', False),
    ('ultra', 'normal', 'ultra', 'L0', False),
    ('normal', 'normal', 'normal', 'L1', True),
    (None, None, 'normal', 'L1', True),
    (None, None, 'ultra', 'L0', True),
    (None, None, 'normal', 'L0', False),
    ('bogus', None, 'ultra', 'L0', False),
    (None, 'bogus', 'ultra', 'L0', False),
    ('', None, 'ultra', 'L0', False),
    (None, None, 'bogus', 'L1', False),
])
def test_fast_gate_lane_compliance_binding(tmp_path, monkeypatch, plan_mode, context_mode, verify_mode, level, expected):
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    _lane_event('fast', tmp_path)
    if plan_mode is not None:
        put(state, 'plan.json', {'route': 'fast', 'mode': plan_mode})
    if context_mode is not None:
        put(state, 'context.yaml', f'route: fast\nmode: {context_mode}\n')
    fingerprint = gate.compute_candidate_fingerprint(tmp_path, state)
    executed_record(state, fingerprint)
    put(state, 'fast-verification.json', {'mode': verify_mode, 'observed_level': level, 'verdict': 'SATISFIED', 'candidate_fingerprint': fingerprint, 'execution_ref': 'automated/runtime.json'})
    g = gate.check_gates('fast', state, tmp_path)
    l = lane.validate_lane('fast', state, DIFF, stage='exit')
    c = compliance.report_compliance('fast', state)
    assert (g['valid'], l['valid'], c['compliant']) == (expected,) * 3, (g['errors'], l['errors'], c['errors'])
    assert g['gate_results']['fast-path-execution']['status'] == ('PASS' if expected else 'FAIL')

@pytest.mark.parametrize('plan_mode,explicit,expected', [('normal', 'ultra', False), ('ultra', 'normal', False), (None, 'normal', False), (None, 'ultra', True)])
def test_explicit_mode_cannot_override_binding(tmp_path, monkeypatch, plan_mode, explicit, expected):
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    _lane_event('fast', tmp_path)
    if plan_mode:
        put(state, 'plan.json', {'mode': plan_mode})
    fp = gate.compute_candidate_fingerprint(tmp_path, state)
    executed_record(state, fp)
    put(state, 'fast-verification.json', {'mode': 'ultra', 'observed_level': 'L0', 'verdict': 'SATISFIED', 'candidate_fingerprint': fp, 'execution_ref': 'automated/runtime.json'})
    assert lane.validate_lane('fast', state, DIFF, stage='exit', mode=explicit)['valid'] is expected
    assert gate.check_gates('fast', state, tmp_path, mode=explicit)['valid'] is expected


def test_classification_binds_declared_modes_without_future_verification(tmp_path):
    put(tmp_path, 'plan.json', {'mode': 'normal'})
    assert lane.validate_lane('fast', tmp_path, DIFF, mode='normal')['valid']
    assert not lane.validate_lane('fast', tmp_path, DIFF, mode='ultra')['valid']
    put(tmp_path, 'context.yaml', 'mode: ultra\n')
    assert not lane.validate_lane('fast', tmp_path, DIFF)['valid']
