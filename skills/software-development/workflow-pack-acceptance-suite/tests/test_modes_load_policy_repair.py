"""Exact approved tokens, inherited route gates and lazy dependency discovery."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import test_original_audit_obligations_repair as original

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import route_contracts as contracts
import lane_contract_validator as lane

MODES = ('doc-only', 'ops-change', 'perf-only', 'data-mutation')


@pytest.fixture(autouse=True)
def fixture_secret(monkeypatch):
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', original.SECRET)



@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('stage', ('classification', 'implementation', 'exit'))
def test_overlay_preserves_original_route_contract(mode, stage):
    manifest = contracts.load_route_contracts()
    result = contracts.resolve_mode_contract('full', mode, stage, manifest)
    assert result['kind'] == 'overlay'
    assert result['mode'] == mode and result['route'] == 'full'
    assert result['gates'] == manifest['routes']['full']['gates']
    assert result['verification_level'] == 'L3'
    assert result['final_verification_required'] is True
    assert result['obligations'] == manifest['modes'][mode]['obligations']


@pytest.mark.parametrize('mode', ('doc_only', 'DOC-ONLY', ' doc-only', 'perf-optimize',
    'ops', 'data', 'refactor ', '', None, 3))
def test_unknown_original_tokens_are_not_repaired(mode):
    with pytest.raises(ValueError, match='Unknown mode'):
        contracts.resolve_mode_contract('full', mode, 'classification')


@pytest.mark.parametrize('route,mode', [('lean', 'normal'), ('full', 'ultra'),
    ('audit', 'refactor'), ('fast', 'ops-change')])
def test_overlay_never_replaces_primary_mode(route, mode):
    with pytest.raises(ValueError, match='not allowed'):
        contracts.resolve_mode_contract(route, mode, 'classification')


@pytest.mark.parametrize('mode', MODES)
def test_registered_modes_keep_stage_readiness_and_exit_gates(tmp_path, mode):
    original.put(tmp_path, 'plan.json', {'mode': mode})
    result = lane.validate_lane('full', tmp_path, original.DIFF, stage='classification', mode=mode)
    assert result['valid'], result['errors']
    result = lane.validate_lane('full', tmp_path, original.DIFF, stage='implementation', mode=mode)
    assert not result['valid'] and any('spec' in e for e in result['errors'])
    original.put(tmp_path, 'spec.md', '# approved mode scope')
    original.put(tmp_path, 'tdd.json', {'status': 'SKIPPED', 'waiver': {
        'reason': 'explicit mode-specific approved exception', 'approved_by': 'fixture-owner'}})
    result = lane.validate_lane('full', tmp_path, original.DIFF, stage='implementation', mode=mode)
    assert result['valid'], result['errors']
    result = lane.validate_lane('full', tmp_path, original.DIFF, stage='exit', mode=mode)
    assert not result['valid'], 'mode alone must not satisfy full exit'
    assert result['contract']['gates'] == contracts.load_route_contracts()['routes']['full']['gates']


@pytest.mark.parametrize('mode', MODES)
def test_registered_mode_has_real_inherited_full_exit(tmp_path, mode):
    state = original.full(tmp_path)
    plan = json.loads((state / 'plan.json').read_text())
    plan['mode'] = mode
    original.put(state, 'plan.json', plan)
    result = lane.validate_lane('full', state, original.DIFF, stage='exit', mode=mode)
    assert result['valid'], result['errors']
    original.assert_valid(tmp_path, 'full', state)


def test_shared_index_is_discovery_not_activation():
    shared = (PACK / 'workflow-shared-references/SKILL.md').read_text()
    policy = (PACK / 'workflow-shared-references/references/runtime-load-policy.md').read_text()
    assert 'lazy index' in shared
    assert 'Every skill loads the global canon' not in shared
    assert 'ensures shared references are available when any pack skill is activated' not in shared
    assert 'not a runtime preload' in shared
    assert 'overlay' in policy and 'primary' in policy
    assert 'real token/runtime savings require separate measurement' in policy
