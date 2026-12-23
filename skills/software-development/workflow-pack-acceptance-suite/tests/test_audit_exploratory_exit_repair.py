"""Scoped audit baseline and exploratory closeout regressions, real CLI authority."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
import test_original_audit_obligations_repair as helpers

gate = helpers.gate
lane = helpers.lane


@pytest.fixture(autouse=True)
def guard_secret(monkeypatch):
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', helpers.SECRET)


def audit(root):
    source = helpers.put(root, 'src/source.py', 'VALUE = 1\n')
    state = helpers.signed_state(root, 'audit')
    helpers.put(state, 'audit-report.json', {
        'scope': 'src', 'evidence': ['src/source.py inspected directly'],
        'findings': [], 'handoff': 'no implementation authorized'})
    helpers.put(state, 'audit-scope.json', {
        'candidate_root': str(root.resolve()), 'paths': ['src'],
        'source_fingerprints_before': {'src/source.py': hashlib.sha256(source.read_bytes()).hexdigest()}})
    return state, source


def assert_exit(root, route, state, valid):
    result = gate.check_gates(route, state, root)
    assert result['valid'] is valid, result['errors']
    # State is canonical, so exit binds the same project root despite caller cwd.
    result = lane.validate_lane(route, state, helpers.DIFF, stage='exit')
    assert result['valid'] is valid, result['errors']
    process, report = helpers.ci(root, route, state)
    assert process.returncode == (0 if valid else 1), report
    assert report['compliant'] is valid
    if not valid:
        assert report['gates'][0]['status'] == 'FAIL'


@pytest.mark.parametrize('mutation', ['edit', 'delete', 'add', 'symlink', 'baseline-missing', 'root-mismatch', 'scope-mismatch'])
def test_audit_controlled_source_mutations_rejected(tmp_path, mutation):
    state, source = audit(tmp_path)
    assert_exit(tmp_path, 'audit', state, True)
    if mutation == 'edit':
        source.write_text('VALUE = 2\n')
    elif mutation == 'delete':
        source.unlink()
    elif mutation == 'add':
        helpers.put(tmp_path, 'src/new.py', 'VALUE = 3\n')
    elif mutation == 'symlink':
        source.unlink()
        source.symlink_to(helpers.put(tmp_path, 'outside.py', 'VALUE = 1\n'))
    elif mutation == 'baseline-missing':
        (state / 'audit-scope.json').unlink()
    else:
        data = json.loads((state / 'audit-scope.json').read_text())
        if mutation == 'root-mismatch':
            data['candidate_root'] = str(tmp_path.parent)
        else:
            data['paths'] = ['other']
        helpers.put(state, 'audit-scope.json', data)
    assert_exit(tmp_path, 'audit', state, False)


def test_audit_allows_report_state_scratch_and_uncontrolled_files(tmp_path):
    state, _ = audit(tmp_path)
    helpers.put(state, 'observations.json', {'result': 'observed bounded scope'})
    helpers.put(tmp_path, 'scratch/report.md', 'Evidence-backed report\n')
    helpers.put(tmp_path, 'uncontrolled.txt', 'outside src audit scope\n')
    assert_exit(tmp_path, 'audit', state, True)


def test_audit_root_scope_excludes_only_evidence_locations(tmp_path):
    state, source = audit(tmp_path)
    helpers.put(state, 'audit-report.json', {'scope': '.', 'evidence': ['project inspected directly'],
        'findings': [], 'handoff': 'no implementation authorized'})
    data = json.loads((state / 'audit-scope.json').read_text())
    data['paths'] = ['.']
    helpers.put(state, 'audit-scope.json', data)
    helpers.put(tmp_path, 'scratch/report.md', 'report may change\n')
    assert_exit(tmp_path, 'audit', state, True)
    helpers.put(tmp_path, 'new-source.py', 'VALUE = 2\n')
    assert_exit(tmp_path, 'audit', state, False)


def exploratory(root):
    state = helpers.signed_state(root, 'exploratory')
    now = datetime.now(timezone.utc)
    data = {'decision': 'discard', 'no_brief': True,
        'evidence': ['Inspected parser branches and compared observed failure behavior'],
        'reason': 'Observed result rejects the candidate approach; stop this experiment',
        'started_at': (now - timedelta(minutes=10)).isoformat(), 'ended_at': now.isoformat()}
    helpers.put(state, 'exploratory-closeout.json', data)
    return state, data


@pytest.mark.parametrize('mutation', ['decision-only', 'missing-evidence', 'missing-result',
    'missing-time', 'invalid-time', 'naive-time', 'future', 'reversed', 'timeout-keep', 'exact-timeout',
    'list-decision', 'list-verdict', 'bad-execution'])
def test_exploratory_invalid_exit_rejected(tmp_path, mutation):
    state, data = exploratory(tmp_path)
    assert_exit(tmp_path, 'exploratory', state, True)
    if mutation == 'decision-only':
        data = {'decision': 'keep'}
    elif mutation == 'missing-evidence':
        data.pop('evidence')
    elif mutation == 'missing-result':
        data.pop('reason')
    elif mutation == 'missing-time':
        data.pop('started_at')
    elif mutation == 'invalid-time':
        data['started_at'] = 'not a deadline'
    elif mutation == 'naive-time':
        data['started_at'] = datetime.now().isoformat()
    elif mutation == 'future':
        data['ended_at'] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    elif mutation == 'reversed':
        data['started_at'], data['ended_at'] = data['ended_at'], data['started_at']
    elif mutation == 'exact-timeout':
        data.update(decision='keep', started_at=(datetime.fromisoformat(data['ended_at']) - timedelta(hours=2)).isoformat())
    elif mutation == 'list-decision':
        data['decision'] = []
    elif mutation == 'list-verdict':
        data.update(no_brief=False, experiment='Read actual parser branches', next='Stop this experiment', verdict=[])
    elif mutation == 'timeout-keep':
        data.update(decision='keep', started_at=(datetime.now(timezone.utc) - timedelta(hours=3)).isoformat())
    else:
        data['execution_ref'] = 'missing-runtime.json'
    helpers.put(state, 'exploratory-closeout.json', data)
    assert_exit(tmp_path, 'exploratory', state, False)


def test_exploratory_truthful_timeout_and_followup(tmp_path):
    state, data = exploratory(tmp_path)
    data.update(decision='next', verdict='INCONCLUSIVE',
        started_at=(datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(),
        shortfall='Timebox expired before the throughput evidence target was reached',
        next='Stop this spike; separately authorize a bounded throughput comparison')
    helpers.put(state, 'exploratory-closeout.json', data)
    assert_exit(tmp_path, 'exploratory', state, True)


def test_exploratory_full_result_requires_experiment_and_next(tmp_path):
    state, data = exploratory(tmp_path)
    data.update(no_brief=False, experiment='Compare parser branches against a captured failing input',
        result='The alternate parser rejects the malformed input deterministically',
        verdict='INVALIDATED', next='Stop; no implementation is authorized')
    helpers.put(state, 'exploratory-closeout.json', data)
    assert_exit(tmp_path, 'exploratory', state, True)
    data.pop('experiment')
    helpers.put(state, 'exploratory-closeout.json', data)
    assert_exit(tmp_path, 'exploratory', state, False)


def test_audit_empty_controlled_directory_symlink_rejected(tmp_path):
    state, source = audit(tmp_path)
    source.unlink()
    data = json.loads((state / 'audit-scope.json').read_text())
    data['source_fingerprints_before'] = {}
    helpers.put(state, 'audit-scope.json', data)
    assert_exit(tmp_path, 'audit', state, True)
    (tmp_path / 'src').rmdir()
    external = tmp_path / 'uncontrolled-dir'
    external.mkdir()
    (tmp_path / 'src').symlink_to(external, target_is_directory=True)
    assert_exit(tmp_path, 'audit', state, False)


def test_lane_exit_cli_binds_explicit_candidate_from_other_cwd(tmp_path):
    state, source = audit(tmp_path)
    args = ('--lane', 'audit', '--state-dir', str(state), '--candidate-root', str(tmp_path),
            '--stage', 'exit', '--json')
    process = helpers.run(helpers.SCRIPTS / 'lane_contract_validator.py', tmp_path.parent, *args)
    assert process.returncode == 0, process.stdout + process.stderr
    assert json.loads(process.stdout)['valid'] is True
    source.write_text('VALUE = 9\n')
    process = helpers.run(helpers.SCRIPTS / 'lane_contract_validator.py', tmp_path.parent, *args)
    assert process.returncode == 1, process.stdout + process.stderr
    assert json.loads(process.stdout)['valid'] is False
