"""Archive fallback must consume explicit supported Green inputs, not discard them."""
import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from test_final_green_closure_repair import lawful_full_state
from test_route_contract_enforcement import _lane_event
from test_business_runner_workspace_simplification import actual_xml

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import archive_ledger as archive
import gate_enforcer as gate
spec = importlib.util.spec_from_file_location('archive_inputs_green', PACK / 'final-verification/scripts/green_contract_validator.py')
assert spec and spec.loader
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


@pytest.fixture
def lawful_fast(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    state = lawful_full_state(tmp_path, monkeypatch)
    _lane_event('fast', tmp_path)
    plan = json.loads((state / 'plan.json').read_text())
    plan.update(route='fast', mode='normal')
    (state / 'plan.json').write_text(json.dumps(plan))
    verification = json.loads((state / 'verification.json').read_text())
    verification.update(required_level='L1', observed_level='L1')
    (state / 'verification.json').write_text(json.dumps(verification))
    (state / 'fast-verification.json').write_text(json.dumps(dict(
        mode='normal', observed_level='L1', verdict='SATISFIED',
        candidate_fingerprint=verification['candidate_fingerprint'], execution_ref='automated/test-evidence.json')))
    primary = json.loads((state / 'final-tests.json').read_text())
    assert primary['machine']['passed'] == 3 and len(primary['machine']['test_ids']) == 3
    (state / 'explicit.xml').write_text(ET.tostring(actual_xml(primary['machine']), encoding='unicode'))
    checked = gate.check_gates('fast', state, tmp_path)
    assert checked['valid'] and checked.get('final_green_replay') is None
    return tmp_path, state, verification


def inputs(fixture, **options):
    root, state, verification = fixture
    verification['green_contract_inputs'].update(options)
    (state / 'verification.json').write_text(json.dumps(verification))
    return root, state


def archive_refused(root, state):
    try:
        archive.archive_precheck('fast', state, root)
    except ValueError:
        return True
    return False


@pytest.mark.parametrize('case', ['malformed', 'contradictory-counts', 'missing-ref'])
def test_archive_fallback_rejects_explicit_xml_rejected_by_actual_green(lawful_fast, case):
    root, state = inputs(lawful_fast, xml_path='explicit.xml')
    xml = state / 'explicit.xml'
    if case == 'malformed':
        xml.write_text('deliberately malformed referenced XML')
    elif case == 'contradictory-counts':
        document = ET.fromstring(xml.read_text())
        document.set('tests', str(int(document.get('tests')) + 99))
        xml.write_text(ET.tostring(document, encoding='unicode'))
    else:
        xml.unlink()
    direct = green.evaluate_contract('L1', str(state / 'final-tests.json'), [], 'main', None,
        xml_path=str(xml), candidate_root=root, state_dir=state, fast_lane=True)
    assert direct['verdict'] == 'UNSATISFIED'
    assert archive_refused(root, state)


def test_fallback_preserves_existing_explicit_unsatisfied_primary_guard(lawful_fast):
    root, state, _ = lawful_fast
    primary_path = state / 'final-tests.json'
    primary = json.loads(primary_path.read_text())
    primary['verdict'] = 'UNSATISFIED'
    primary_path.write_text(json.dumps(primary))
    assert archive_refused(root, state)


def test_archive_fallback_accepts_actual_valid_explicit_xml(lawful_fast):
    root, state = inputs(lawful_fast, xml_path='explicit.xml')
    fingerprint, verification = archive.archive_precheck('fast', state, root)
    assert fingerprint == verification['candidate_fingerprint']


@pytest.mark.parametrize('key,value', [
    ('required', 'L0'), ('fast_lane', False), ('fast_lane', 1),
    ('candidate_root', '/different-root'), ('state_dir', '/different-state'), ('lane_id', 'different-lane'),
])
def test_fallback_cannot_accept_explicit_route_context_overrides(lawful_fast, key, value):
    root, state = inputs(lawful_fast, **{key: value})
    assert archive_refused(root, state)


def test_fallback_rejects_unknown_required_coverage_input(lawful_fast):
    root, state = inputs(lawful_fast, coverage_path='unknown-coverage.json')
    assert archive_refused(root, state)


@pytest.mark.parametrize('value', ['missing-checker.py', 'absolute-missing', '', 7])
def test_missing_or_invalid_explicit_tool_guard_cannot_be_discarded(lawful_fast, value):
    root, state, _ = lawful_fast
    if value == 'absolute-missing':
        value = str(root / 'absent-checker.py')
    if isinstance(value, str) and value:
        assert not (Path(value) if Path(value).is_absolute() else state / value).exists()
    inputs(lawful_fast, tool_guard_path=value)
    assert archive_refused(root, state)


@pytest.mark.parametrize('key,value', [
    ('locale', 'unsupported-locale'), ('regression_check', 'yes'),
    ('workspace_evidence', 'workspace-one.json'), ('base_branch', 7),
])
def test_supported_input_types_are_checked_without_changing_schema(lawful_fast, key, value):
    root, state = inputs(lawful_fast, **{key: value})
    assert archive_refused(root, state)


def test_explicit_missing_regression_baseline_ref_is_not_ignored(lawful_fast):
    root, state = inputs(lawful_fast, regression_baseline='missing-baseline.json')
    assert not (state / 'missing-baseline.json').exists()
    assert archive_refused(root, state)


@pytest.mark.parametrize('absolute', [False, True])
def test_explicit_xml_refs_remain_state_relative_without_traversal(lawful_fast, absolute):
    root, state, _ = lawful_fast
    value = str(state / 'explicit.xml') if absolute else '../state/explicit.xml'
    inputs(lawful_fast, xml_path=value)
    assert archive_refused(root, state)


def test_matching_explicit_context_and_supported_options_remain_valid(lawful_fast):
    root, state, verification = lawful_fast
    inputs(lawful_fast, required='L1', fast_lane=True, candidate_root=str(root), state_dir=str(state),
           lane_id=verification['lane_id'], locale='zh', regression_check=False,
           tool_guard_path=None, xml_path='explicit.xml')
    fingerprint, verified = archive.archive_precheck('fast', state, root)
    assert fingerprint == verified['candidate_fingerprint']


def test_fast_regression_flag_does_not_invent_nonfast_baseline_requirement(lawful_fast):
    root, state, verification = lawful_fast
    verification['green_contract_inputs'].pop('regression_baseline')
    inputs(lawful_fast, regression_check=True)
    fingerprint, verified = archive.archive_precheck('fast', state, root)
    assert fingerprint == verified['candidate_fingerprint']
