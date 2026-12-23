"""Accepted scope, historical identities and invocation-local real replay."""
import hashlib
import importlib.util
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('business_green_scope', PACK / 'final-verification/scripts/green_contract_validator.py')
green = importlib.util.module_from_spec(spec)
spec.loader.exec_module(green)


def capture(root, state, command, name, cwd=None):
    cwd = cwd or root
    started = datetime.now(timezone.utc).isoformat()
    run, machine = green._replay_runner(command, cwd, state)
    output = run.stdout + run.stderr
    raw = state / (name + '.raw')
    raw.write_text(output)
    data = dict(command=command, cwd=str(cwd), candidate_root=str(root), state_dir=str(state),
                exit_code=run.returncode, output=output, machine=machine,
                candidate_fingerprint=green.compute_candidate_fingerprint(root, state),
                fingerprint_version=green.FINGERPRINT_VERSION, dependency_context=green.dependency_context(),
                execution_id=str(uuid.uuid4()), started_at=started,
                completed_at=datetime.now(timezone.utc).isoformat(),
                output_ref=raw.name, output_sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
    path = state / (name + '.json')
    path.write_text(json.dumps(data))
    return path


def accepted(root, state, command, *, cwd=None, cross=None):
    plan = dict(approval_state='approved', approved_by='user', implementer_id='builder', plan_revision='accepted-v1',
                acceptance_criteria=[dict(id='AC1', text='all business tests', source_ref='request.md')],
                verification_scope=dict(packages=[dict(id='app', command=command, cwd=str(cwd or root), test_root='.')],
                                        workspace=dict(command=command, cwd=str(root)), cross_package_checks=cross or []))
    (state / 'plan.json').write_text(json.dumps(plan))
    return plan


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    root = tmp_path / 'candidate'; root.mkdir()
    state = root / '.hermes/state'; state.mkdir(parents=True)
    (root / 'test_business.py').write_text(
        "from pathlib import Path\n"
        "def test_ac1():\n"
        "    marker = Path('.hermes/state/runs')\n"
        "    marker.write_text(marker.read_text() + 'run\\n' if marker.exists() else 'run\\n')\n"
        "    assert not Path('.hermes/state/fail').exists()\n"
        "def test_ac2(): assert True\n")
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider']
    accepted(root, state, command)
    baseline = capture(root, state, command, 'baseline')
    primary = capture(root, state, command, 'current')
    (state / 'runs').unlink()
    return root, state, command, baseline, primary


def evaluate(candidate, *, primary=None, reports=None, baseline=None, level='L3'):
    root, state, _, history, current = candidate
    return green.evaluate_contract(level, str(primary or current), [str(p) for p in (reports if reports is not None else [current])],
                                   'main', None, regression_baseline=str(baseline or history), candidate_root=root, state_dir=state)


def test_single_green_test_cannot_promote_uncovered_package(candidate):
    root, state, command, _, _ = candidate
    (root / 'test_missing.py').write_text('def test_ac3(): assert False\n')
    subset = capture(root, state, command + ['test_business.py::test_ac1'], 'subset')
    result = evaluate(candidate, primary=subset, level='L2')
    assert result['verdict'] == 'UNSATISFIED', result
    assert result['observed_level'] == 'L1', result


@pytest.mark.parametrize('mutation', ['missing', 'self-approved', 'unapproved'])
def test_report_self_declared_scope_cannot_replace_accepted_plan(candidate, mutation):
    root, state, _, _, current = candidate
    plan = json.loads((state / 'plan.json').read_text())
    if mutation == 'missing': (state / 'plan.json').unlink()
    else:
        plan['approved_by'] = 'builder' if mutation == 'self-approved' else ''
        (state / 'plan.json').write_text(json.dumps(plan))
    data = json.loads(current.read_text()); data['verification_scope'] = plan['verification_scope']
    current.write_text(json.dumps(data))
    assert evaluate(candidate, level='L2')['verdict'] == 'UNSATISFIED'


def test_workspace_repeating_subset_is_not_full_workspace(candidate):
    root, state, command, _, _ = candidate
    subset = capture(root, state, command + ['test_business.py::test_ac1'], 'subset')
    assert evaluate(candidate, reports=[subset, subset])['verdict'] == 'UNSATISFIED'


@pytest.mark.parametrize('mutation', ['samepath', 'copy', 'same-execution', 'missing-time', 'missing-id', 'raw-tamper'])
def test_baseline_requires_distinct_retained_historical_execution(candidate, mutation):
    root, state, _, baseline, current = candidate
    data = json.loads(baseline.read_text())
    if mutation == 'samepath': baseline = current
    elif mutation == 'copy': baseline.write_bytes(current.read_bytes())
    elif mutation == 'same-execution': data['execution_id'] = json.loads(current.read_text())['execution_id']
    elif mutation == 'missing-time': data.pop('started_at')
    elif mutation == 'missing-id': data.pop('execution_id')
    else: (state / data['output_ref']).write_text('tampered historical raw')
    if mutation not in ('samepath', 'copy', 'raw-tamper'): baseline.write_text(json.dumps(data))
    assert evaluate(candidate, baseline=baseline)['verdict'] == 'UNSATISFIED'


def test_real_history_accepts_old_dependency_without_rebinding(candidate):
    _, _, _, baseline, _ = candidate
    data = json.loads(baseline.read_text()); data['dependency_context']['historical'] = 'old-pack'
    baseline.write_text(json.dumps(data))
    result = evaluate(candidate)
    assert result['verdict'] == 'SATISFIED', result


def test_historical_passing_identity_cannot_disappear_at_same_count(candidate):
    _, _, _, baseline, _ = candidate
    data = json.loads(baseline.read_text())
    old = data['machine']['test_ids'][0]
    data['machine']['test_ids'][0] = 'test_business.py::test_required_historical'
    data['machine']['test_results']['test_business.py::test_required_historical'] = data['machine']['test_results'].pop(old)
    baseline.write_text(json.dumps(data))
    assert evaluate(candidate)['verdict'] == 'UNSATISFIED'


def test_missing_cross_boundary_evidence_is_rejected(candidate):
    root, state, command, _, _ = candidate
    plan = json.loads((state / 'plan.json').read_text())
    (root / 'test_cross.py').write_text('def test_journey(): assert False\n')
    plan['verification_scope']['cross_package_checks'] = [dict(id='journey', ac_ids=['AC1'], command=command + ['test_cross.py::test_journey'])]
    (state / 'plan.json').write_text(json.dumps(plan))
    # Refresh valid subset provenance so failure is real missing scope, not drift.
    subset = capture(root, state, command + ['test_business.py'], 'subset')
    assert evaluate(candidate, primary=subset, reports=[subset])['verdict'] == 'UNSATISFIED'


def test_same_evaluation_replays_once_each_independent_evaluation_replays(candidate):
    _, state, _, _, current = candidate
    for expected in (1, 2):
        result = evaluate(candidate, reports=[current, current])
        assert result['verdict'] == 'SATISFIED', result
        assert len((state / 'runs').read_text().splitlines()) == expected


def test_each_retained_reference_is_checked_even_when_runner_deduplicates(candidate):
    _, state, _, _, current = candidate
    second = state / 'second.json'; second.write_bytes(current.read_bytes())
    data = json.loads(second.read_text()); data['tests_total'] = 999
    second.write_text(json.dumps(data))
    assert evaluate(candidate, reports=[current, second])['verdict'] == 'UNSATISFIED'


def test_second_call_real_failure_cannot_use_disk_pass(candidate):
    _, state, _, _, _ = candidate
    assert evaluate(candidate)['verdict'] == 'SATISFIED'
    (state / 'fail').touch()
    result = evaluate(candidate)
    assert result['verdict'] == 'UNSATISFIED'
    assert len((state / 'runs').read_text().splitlines()) == 2


def test_safe_subproject_cwd_replays_candidate_sources(candidate):
    root, state, command, _, _ = candidate
    sub = root / 'package'; sub.mkdir()
    (sub / 'test_sub.py').write_text('def test_sub(): assert True\n')
    path = capture(root, state, command, 'sub', cwd=sub)
    result = green.check_test_provenance(str(path), candidate_root=root, state_dir=state)
    assert result[0] == 'PASS', result


@pytest.mark.parametrize('location', ['escape', 'symlink', 'state'])
def test_unsafe_cwd_is_rejected_before_execution(candidate, location):
    root, state, _, _, current = candidate
    if location == 'escape': cwd = root.parent
    elif location == 'state': cwd = state
    else:
        cwd = root / 'linked'; cwd.symlink_to(root, target_is_directory=True)
    data = json.loads(current.read_text()); data['cwd'] = str(cwd)
    current.write_text(json.dumps(data))
    assert green.check_test_provenance(str(current), candidate_root=root, state_dir=state)[0] == 'FAIL'
    assert not (state / 'runs').exists()
