"""Native business-final regressions: history, context recursion and scope IDs."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from test_business_green_scope import accepted, capture, green
from test_final_green_closure_repair import gate, lawful_full_state

MARKER = 'HERMES_FINAL_GREEN_REPLAY_ACTIVE'
PACK = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('repair', [False, True], ids=['deleted-failure', 'real-app-repair'])
def test_required_failed_history_cannot_be_deleted(tmp_path, monkeypatch, repair):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    root = tmp_path / 'candidate'; root.mkdir()
    state = root / '.hermes/state'; state.mkdir(parents=True)
    app = root / 'payment.py'
    app.write_text('def charge(amount): return amount * 2\n')
    tests = root / 'test_payment.py'
    normal = 'from payment import charge\ndef test_normal(): assert charge(10) > 0\n'
    invariant = 'def test_required_no_double_charge(): assert charge(10) == 10\n'
    tests.write_text(normal + invariant)
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider']
    accepted(root, state, command, cross=[dict(id='payment-journey', ac_ids=['AC1'], command=command)])
    baseline = capture(root, state, command, 'baseline')
    history = json.loads(baseline.read_text())
    assert (history['machine']['passed'], history['machine']['failed']) == (1, 1)
    frozen_test = tests.read_bytes()
    if repair:
        app.write_text('def charge(amount): return amount\n')
        assert tests.read_bytes() == frozen_test
    else:
        tests.write_text(normal)
    current = capture(root, state, command, 'current')
    now = json.loads(current.read_text())
    result = green.evaluate_contract('L3', str(current), [str(current)], 'main', None,
                                    regression_baseline=str(baseline), candidate_root=root, state_dir=state)
    missing = sorted(set(history['machine']['test_ids']) - set(now['machine']['test_ids']))
    print(json.dumps(dict(scenario='repaired-app' if repair else 'deleted-required-failure',
                         baseline_counts=[1, 1], missing_ids=missing, verdict=result['verdict'])))
    assert result['verdict'] == ('SATISFIED' if repair else 'UNSATISFIED'), result
    assert missing == ([] if repair else ['test_payment.py::test_required_no_double_charge'])


def test_native_final_producer_allows_disjoint_full_fixture_and_rejects_same_context(tmp_path, monkeypatch):
    initial_marker = os.environ.get(MARKER)
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    inner = tmp_path / 'inner'; inner.mkdir()
    inner_state = lawful_full_state(inner, monkeypatch)
    outer = tmp_path / 'outer'; outer.mkdir()
    state = outer / '.hermes/state'; state.mkdir(parents=True)
    # The outer runner really imports the gate and executes a complete inner L3.
    # No marker is unset, no test is excluded and neither Green call is mocked.
    source = f'''import json, os, sys, unittest
from pathlib import Path
sys.path.insert(0, {str(PACK / 'workflow-shared-references/scripts')!r})
import gate_enforcer as gate
initial_marker = {initial_marker!r}
class NativeContexts(unittest.TestCase):
    def test_native_contexts(self):
        previous = os.environ.get({MARKER!r})
        inner = gate.check_gates('full', Path({str(inner_state)!r}), Path({str(inner)!r}))
        self.assertTrue(inner['valid'], inner['errors'])
        self.assertEqual(os.environ.get({MARKER!r}), previous)
        independent_state = gate.check_gates('full', Path({str(tmp_path / 'independent-state')!r}))
        self.assertFalse(any('Recursive' in e for e in independent_state['errors']), independent_state)
        if previous is not None:
            self.assertTrue(previous.startswith('{{'), previous)
            context = json.loads(previous)
            self.assertIn(context, (json.loads(initial_marker) if initial_marker is not None else None,
                                    {{'candidate_root': {str(outer)!r}, 'state_dir': {str(state)!r}}}))
            active_root, active_state = Path(context['candidate_root']), Path(context['state_dir'])
            for target in (active_state, active_state / 'nested', active_state.parent):
                same = gate.check_gates('full', target, active_root)
                self.assertFalse(same['valid'])
                self.assertTrue(any('Recursive' in e for e in same['errors']), same)
            same_entry = gate._replay_final_green({{}}, 'full', active_state, active_root, '')
            self.assertFalse(same_entry[0])
            self.assertIn('Recursive', same_entry[1])
'''
    (outer / 'test_contexts.py').write_text(source)
    command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-v']
    accepted(outer, state, command)
    baseline = capture(outer, state, command, 'baseline')
    current = capture(outer, state, command, 'current')
    assert json.loads(current.read_text())['exit_code'] == 0
    verification = dict(dependency_context=green.dependency_context(), lane_id='native-outer',
                        green_contract_inputs=dict(test_output_path=current.name,
                                                   workspace_evidence=[current.name], regression_baseline=baseline.name))
    fingerprint = gate.compute_candidate_fingerprint(outer, state)
    result = gate._replay_final_green(verification, 'full', state, outer, fingerprint)
    print(json.dumps(dict(scenario='actual-native-producer', result=result)))
    assert result[0], result
    assert os.environ.get(MARKER) == initial_marker
    # A nested independent final replay must restore its caller's context.
    previous = json.dumps(dict(candidate_root=str(tmp_path / 'other-candidate'), state_dir=str(tmp_path / 'other-state')))
    monkeypatch.setenv(MARKER, previous)
    assert gate._replay_final_green(verification, 'full', state, outer, fingerprint)[0]
    assert os.environ[MARKER] == previous


@pytest.mark.parametrize('value', ['1', '{bad', '{}', '[]', '{"candidate_root":"relative","state_dir":"/state"}',
                                 '{"candidate_root":"/candidate","state_dir":"relative"}',
                                 '{"candidate_root":"/candidate/../candidate","state_dir":"/state"}',
                                 '{"candidate_root":"/candidate","state_dir":"/state/"}',
                                 '{"candidate_root":"/candidate","state_dir":"/state","extra":1}', ''])
def test_legacy_or_malformed_recursion_context_fails_closed(tmp_path, monkeypatch, value):
    monkeypatch.setenv(MARKER, value)
    report = gate.check_gates('full', tmp_path / 'state', tmp_path)
    assert not report['valid']
    assert any('Recursive' in error for error in report['errors']), report
    result = gate._replay_final_green({}, 'full', tmp_path / 'state', tmp_path, '')
    assert not result[0] and 'Recursive' in result[1], result


@pytest.mark.parametrize('mutation', ['short-valid', 'empty', 'placeholder', 'normalized-duplicate', 'short-evidence', 'implementer'])
def test_full_primary_scope_is_identifier_not_evidence_paragraph(tmp_path, monkeypatch, mutation):
    state = lawful_full_state(tmp_path, monkeypatch)
    first = state / 'reviews/independent-a.json'
    second = state / 'reviews/independent-b.json'
    a, b = json.loads(first.read_text()), json.loads(second.read_text())
    a['primary_scope'], b['primary_scope'] = 'derive-RA', 'audit-RB'
    if mutation == 'empty': a['primary_scope'] = ' '
    elif mutation == 'placeholder': a['primary_scope'] = 'TODO'
    elif mutation == 'normalized-duplicate': b['primary_scope'] = '  ＤＥＲＩＶＥ-ＲＡ  '
    elif mutation == 'short-evidence': a['evidence']['logic'] = 'valid'
    elif mutation == 'implementer': a['reviewer'] = 'fixture-implementer'
    first.write_text(json.dumps(a)); second.write_text(json.dumps(b))
    result = gate.check_gates('full', state, tmp_path)
    print(json.dumps(dict(scenario='scope-' + mutation, valid=result['valid'], errors=result['errors'])))
    assert result['valid'] == (mutation == 'short-valid'), result['errors']


from test_business_archive_and_flake_simplification import marked_full, runs, archive


def _outputs_cli(root, state, *extra):
    import subprocess
    return subprocess.run([sys.executable, '-B', str(PACK / 'workflow-shared-references/scripts/gate_enforcer.py'),
                           '--route', 'full', '--candidate-root', str(root), '--state-dir', str(state),
                           '--outputs', str(state), '--verifier-id', 'fixture-final-verifier', '--json', *extra],
                          cwd=root.parent, text=True, capture_output=True)


def _require_outputs_cli():
    import subprocess
    help_result = subprocess.run([sys.executable, '-B', str(PACK / 'workflow-shared-references/scripts/gate_enforcer.py'), '--help'],
                                 capture_output=True, text=True)
    assert help_result.returncode == 0
    assert '--outputs' in help_result.stdout, 'native final owner must support additive --outputs'
    for option in ['--json', '--no-block', '--fingerprint', '--stamp-review', '--verifier-id']:
        assert option in help_result.stdout


def test_one_final_invocation_emits_three_native_reports_and_new_calls_replay(marked_full):
    _require_outputs_cli()
    root, state = marked_full
    # This is only replayable input metadata, explicitly not an executed verdict.
    verify = json.loads((state / 'verification.json').read_text())
    verify.update(status='INPUTS', verdict='NOT-RUN', observed_level='L0')
    (state / 'verification.json').write_text(json.dumps(verify))
    result = _outputs_cli(root, state)
    assert result.returncode == 0, result.stdout + result.stderr
    assert runs(state) == 1
    reports = {name: json.loads((state / (name + '.json')).read_text())
               for name in ['verification', 'gate-results', 'gate-compliance']}
    assert reports['verification']['status'] == 'COMPLETE'
    assert reports['verification']['verdict'] == 'SATISFIED'
    assert reports['gate-results']['valid'] and reports['gate-compliance']['compliant']
    assert reports['gate-compliance']['total_gates'] == 5
    for report in reports.values():
        assert report['candidate_root'] == str(root)
        assert report['state_dir'] == str(state)
        assert report['lane_id'] == 'final-closure-full'
    assert reports['gate-results']['final_green_replay']['verification'] == reports['verification']
    again = _outputs_cli(root, state)
    assert again.returncode == 0, again.stdout + again.stderr
    assert runs(state) == 2
    archive.archive_precheck('full', state, root)
    assert runs(state) == 3
    print(json.dumps(dict(scenario='same-invocation-native-reports', native_runs=[1, 2, 3], gates=5)))


def test_outputs_failure_cannot_promote_forged_disk_pass(marked_full):
    _require_outputs_cli()
    root, state = marked_full
    (state / 'fail-runner').touch()
    for name in ['gate-results', 'gate-compliance']:
        (state / (name + '.json')).write_text(json.dumps(dict(valid=True, compliant=True, status='COMPLETE')))
    result = _outputs_cli(root, state)
    assert result.returncode == 1, result.stdout + result.stderr
    assert runs(state) == 1
    assert json.loads((state / 'verification.json').read_text())['status'] == 'BLOCKED'
    assert not json.loads((state / 'gate-results.json').read_text())['valid']
    assert not json.loads((state / 'gate-compliance.json').read_text())['compliant']


@pytest.mark.parametrize('case', ['output-source', 'output-other-state', 'root', 'state', 'route', 'lane', 'verifier'])
def test_outputs_binding_errors_fail_before_native_runner(marked_full, case):
    _require_outputs_cli()
    root, state = marked_full
    if case.startswith('output-'):
        target = root if case == 'output-source' else state.parent / 'other-state'
        result = _outputs_cli(root, state, '--outputs', str(target))
    else:
        verify = json.loads((state / 'verification.json').read_text())
        key = {'root': 'candidate_root', 'state': 'state_dir', 'route': 'route', 'lane': 'lane_id', 'verifier': 'verifier_id'}[case]
        if case == 'verifier': verify[key] = 'other-verifier'
        elif case == 'lane': verify['green_contract_inputs'][key] = 'other-lane'
        else: verify[key] = 'lean' if case == 'route' else str(root.parent)
        (state / 'verification.json').write_text(json.dumps(verify))
        result = _outputs_cli(root, state)
    assert result.returncode != 0, result.stdout + result.stderr
    assert runs(state) == 0

