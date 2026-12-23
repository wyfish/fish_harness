"""Approved task/batch aggregation contracts; fixtures are not live signoff."""
from __future__ import annotations
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
spec = importlib.util.spec_from_file_location('batch_gate', PACK / 'workflow-shared-references/scripts/gate_enforcer.py')
gate = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(gate)


def put(state, name, data):
    path = state / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def digest(registry):
    return hashlib.sha256(json.dumps(registry, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@pytest.fixture
def setup(tmp_path, monkeypatch):
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    (tmp_path / 'one.py').write_text('ONE = 1\n')
    (tmp_path / 'two.py').write_text('TWO = 2\n')
    registry = dict(schema_version=1, plan_revision='r1', approval_ref='authority/boundaries.json',
                    covered_files=['one.py', 'two.py'], material_ac_ids=['AC1', 'AC2'], boundaries=[
        dict(boundary_id='task-one', review_boundary='task', task_ids=['one'], covered_files=['one.py'], material_ac_ids=['AC1']),
        dict(boundary_id='batch-two', review_boundary='review_batch', task_ids=['two-a', 'two-b'], covered_files=['two.py'], material_ac_ids=['AC2'])])
    fingerprint = gate.compute_candidate_fingerprint(tmp_path, state)
    from test_route_contract_enforcement import _accepted_plan
    put(state, 'plan.json', _accepted_plan('full', ('AC1', 'AC2'), implementer_id='builder', plan_revision='r1', review_boundaries=registry))
    put(state, 'authority/boundaries.json', dict(status='APPROVED', approved_by='user-authority', plan_revision='r1', review_registry_sha256=digest(registry)))
    (state / 'spec.md').write_text('Approved design scope\n')
    for boundary in registry['boundaries']:
        for task in boundary['task_ids']:
            put(state, 'tasks/' + task + '.json', dict(status='complete', plan_revision='r1', review_boundary_ids=[boundary['boundary_id']]))
        bid = boundary['boundary_id']
        for i, role in enumerate(['independent', 'independent', 'acceptance', 'quality']):
            rid = f'{bid}-{i}'
            evidence = dict(grep='criterion maps to source line 1', compile='Python compilation completed successfully', logic='Boundary invariant examined for edge cases', runtime='Focused pytest returned successful assertions') if role == 'independent' else dict(acceptance_matrix='Every criterion maps to current evidence', independent_evidence_refs=[f'{bid}-0', f'{bid}-1'], gap_checks='No missing or conflicting evidence found') if role == 'acceptance' else dict(automated_checks_ref='evidence/checks.json', manual_findings='Coupling and maintainability checked carefully', risk_findings='Security and dependencies have no unresolved issues')
            review = dict(boundary, review_id=rid, review_type=role, status='active', verdict='PASS', blocking_findings=0, reviewer_id=rid, primary_scope=f'primary surface {i}', candidate_fingerprint=fingerprint, evidence=evidence, plan_revision='r1', per_ac_verdict={ac: {'status': 'met', 'evidence': 'runtime probe output shows the specified value'} for ac in boundary['material_ac_ids']}, residual_risks=['Out-of-scope retry path unchanged; the caller must not fan out'], review_registry_sha256=digest(registry), execution_refs=dict(compile='evidence/run.json', runtime='evidence/run.json'))
            put(state, f'reviews/{rid}.json', review)
    output = b'Focused command completed with successful assertions\n'
    (state / 'evidence').mkdir()
    (state / 'evidence/output.txt').write_bytes(output)
    put(state, 'evidence/run.json', dict(command=['python3.11', '-c', 'print(1)'], exit_code=0, candidate_fingerprint=fingerprint, output_ref='evidence/output.txt', output_sha256=hashlib.sha256(output).hexdigest()))
    put(state, 'evidence/checks.json', dict(exit_code=0, candidate_fingerprint=fingerprint, output='Automated focused checks completed successfully'))
    put(state, 'verification.json', dict(status='COMPLETE', verdict='SATISFIED', required_level='L3', observed_level='L3', candidate_fingerprint=fingerprint, verifier_id='final-verifier', review_boundary_ids=['task-one', 'batch-two'], review_registry_sha256=digest(registry)))
    monkeypatch.setattr(gate, '_validate_lane_event', lambda *a: None)
    monkeypatch.setattr(gate, '_route_specific_checks', lambda route, state, fp, checks, errors, **kw: checks.update(tdd='PASS'))
    monkeypatch.setattr(gate, '_replay_final_green', lambda *a: (True, 'test isolation only'))
    return tmp_path, state, registry


def run(setup):
    root, state, _ = setup
    return gate.check_gates('full', state, root)


def mutate(state, name, fn):
    data = json.loads((state / name).read_text())
    fn(data)
    put(state, name, data)


def test_two_boundaries_aggregate_without_erasing_first(setup):
    result = run(setup)
    assert result['valid'], result['errors']
    assert set(result['review_boundaries']) == {'task-one', 'batch-two'}
    assert all(v['status'] == 'PASS' for v in result['review_boundaries'].values())


@pytest.mark.parametrize('change', ['fail', 'stale', 'unknown', 'missing', 'identity', 'implementer', 'coverage', 'ac_budget', 'count_lie', 'revision', 'command', 'supersede', 'acceptance_refs', 'quality_candidate', 'duplicate_id', 'final_missing', 'final_duplicate', 'final_identity', 'scope_omission', 'duplicate_ac', 'approval', 'task_superseded', 'task_membership', 'registry_stale', 'kind', 'extra_role'])
def test_aggregation_fail_closed(setup, change, monkeypatch):
    # This case targets the stricter all_distinct handler, not full reuse policy.
    if change == 'identity':
        monkeypatch.setattr(gate, 'contract_identity_rule', lambda route: 'all_distinct')
    root, state, registry = setup
    target = 'reviews/task-one-0.json'
    if change == 'fail': mutate(state, target, lambda d: d.update(verdict='FAIL'))
    elif change == 'stale': mutate(state, target, lambda d: d.update(candidate_fingerprint='old'))
    elif change == 'unknown': mutate(state, target, lambda d: d.update(boundary_id='unknown'))
    elif change == 'missing': (state / target).unlink()
    elif change == 'identity': mutate(state, target, lambda d: d.update(reviewer_id='batch-two-0'))
    elif change == 'implementer': mutate(state, target, lambda d: d.update(reviewer_id='builder'))
    elif change == 'coverage': mutate(state, target, lambda d: d.update(covered_files=[f'f{i}' for i in range(6)]))
    elif change == 'ac_budget': mutate(state, target, lambda d: d.update(material_ac_ids=['a', 'b', 'c', 'd']))
    elif change == 'count_lie': mutate(state, target, lambda d: d.update(changed_files_count=0))
    elif change == 'revision': mutate(state, target, lambda d: d.update(plan_revision='old'))
    elif change == 'command': mutate(state, 'evidence/run.json', lambda d: d.update(command=[]))
    elif change == 'supersede':
        for p in (state / 'reviews').glob('task-one-*.json'): mutate(state, str(p.relative_to(state)), lambda d: d.update(status='superseded'))
    elif change == 'acceptance_refs': mutate(state, 'reviews/task-one-2.json', lambda d: d['evidence'].update(independent_evidence_refs=['batch-two-0', 'batch-two-1']))
    elif change == 'quality_candidate': mutate(state, 'reviews/task-one-3.json', lambda d: d.update(candidate_fingerprint='old'))
    elif change == 'duplicate_id': mutate(state, target, lambda d: d.update(review_id='batch-two-0'))
    elif change == 'final_missing': mutate(state, 'verification.json', lambda d: d.update(review_boundary_ids=['batch-two']))
    elif change == 'final_duplicate': mutate(state, 'verification.json', lambda d: d.update(review_boundary_ids=['task-one', 'batch-two', 'batch-two']))
    elif change == 'final_identity': mutate(state, 'verification.json', lambda d: d.update(verifier_id='task-one-0'))
    elif change in ('scope_omission', 'duplicate_ac'):
        registry = copy.deepcopy(registry)
        if change == 'scope_omission': registry['boundaries'].pop(0)
        else: registry['boundaries'][1]['material_ac_ids'] = ['AC1']
        mutate(state, 'plan.json', lambda d: d.update(review_boundaries=registry))
        mutate(state, 'authority/boundaries.json', lambda d: d.update(review_registry_sha256=digest(registry)))
    elif change == 'approval': mutate(state, 'authority/boundaries.json', lambda d: d.update(status='PROPOSED'))
    elif change == 'task_superseded': mutate(state, 'tasks/one.json', lambda d: d.update(status='superseded'))
    elif change == 'task_membership': mutate(state, 'tasks/one.json', lambda d: d.update(review_boundary_ids=[]))
    elif change == 'registry_stale': mutate(state, target, lambda d: d.update(review_registry_sha256='old'))
    elif change == 'kind': mutate(state, target, lambda d: d.update(review_boundary='review_batch'))
    elif change == 'extra_role': put(state, 'reviews/extra.json', json.loads((state / target).read_text()) | dict(review_id='extra', reviewer_id='extra'))
    result = run(setup)
    assert not result['valid'], change
    assert result['checks']['review_integrity'] == 'FAIL' or result['checks']['verification'].startswith('FAIL'), change


def test_failed_boundary_does_not_rewrite_other_boundary_truth(setup):
    _, state, _ = setup
    mutate(state, 'reviews/task-one-0.json', lambda d: d.update(verdict='FAIL'))
    result = run(setup)
    assert not result['valid']
    assert result['review_boundaries']['task-one']['status'] == 'FAIL'
    assert result['review_boundaries']['batch-two']['status'] == 'PASS'


@pytest.mark.parametrize('value', [None, [], {'boundaries': None}, {'boundaries': []}])
def test_malformed_registry_returns_fail_not_exception(setup, value):
    _, state, _ = setup
    mutate(state, 'plan.json', lambda d: d.update(review_boundaries=value))
    assert not run(setup)['valid']


def test_actual_final_green_rejects_declarative_batch_completion(setup, monkeypatch):
    # Restore the real replay implementation; batch PASS is not final Green.
    spec = importlib.util.spec_from_file_location('actual_batch_gate', PACK / 'workflow-shared-references/scripts/gate_enforcer.py')
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(gate, '_replay_final_green', module._replay_final_green)
    result = run(setup)
    assert not result['valid']
    assert result['checks']['final_green'] == 'FAIL'
    assert all(v['status'] == 'PASS' for v in result['review_boundaries'].values())


@pytest.mark.parametrize('change', ['missing_task', 'old_task', 'bad_membership', 'bool_schema'])
def test_review_findings_fail_closed_with_truthful_boundary(setup, change):
    _, state, registry = setup
    if change == 'missing_task': (state / 'tasks/one.json').unlink()
    elif change == 'old_task': mutate(state, 'tasks/one.json', lambda d: d.update(plan_revision='old'))
    elif change == 'bad_membership': mutate(state, 'tasks/one.json', lambda d: d.update(review_boundary_ids=['wrong']))
    else:
        registry['schema_version'] = True
        mutate(state, 'plan.json', lambda d: d.update(review_boundaries=registry))
        mutate(state, 'authority/boundaries.json', lambda d: d.update(review_registry_sha256=digest(registry)))
        mutate(state, 'verification.json', lambda d: d.update(review_registry_sha256=digest(registry)))
        for p in (state / 'reviews').glob('*.json'):
            mutate(state, str(p.relative_to(state)), lambda d: d.update(review_registry_sha256=digest(registry)))
    result = run(setup)
    assert not result['valid']
    if change != 'bool_schema':
        assert result['review_boundaries']['task-one']['status'] == 'FAIL'
        assert result['review_boundaries']['batch-two']['status'] == 'PASS'


def test_root_green_remains_required(setup, monkeypatch):
    monkeypatch.setattr(gate, '_replay_final_green', lambda *a: (False, 'Actual Green evidence absent'))
    result = run(setup)
    assert not result['valid']
    assert result['checks']['final_green'] == 'FAIL'


def test_legacy_single_boundary_api_still_valid(setup):
    _, state, _ = setup
    mutate(state, 'plan.json', lambda d: d.pop('review_boundaries'))
    for p in (state / 'reviews').glob('batch-two-*.json'): p.unlink()
    for p in (state / 'reviews').glob('*.json'):
        mutate(state, str(p.relative_to(state)), lambda d: [d.pop(k, None) for k in ('boundary_id', 'review_boundary', 'task_ids', 'covered_files', 'material_ac_ids', 'review_registry_sha256')])
        mutate(state, str(p.relative_to(state)), lambda d: d.update(per_ac_verdict={
            ac: {'status': 'met', 'evidence': 'Actual runtime source values satisfy the complete accepted fixture'}
            for ac in ('AC1', 'AC2')}))
    result = run(setup)
    assert result['valid'], result['errors']


def test_boundary_fields_without_registry_fail_closed(setup):
    _, state, _ = setup
    mutate(state, 'plan.json', lambda d: d.pop('review_boundaries'))
    for p in (state / 'reviews').glob('batch-two-*.json'): p.unlink()
    assert not run(setup)['valid']


def test_boundary_coverage_budget_follows_canon(tmp_path):
    """The registered-boundary file budget is the canonical manifest value, both sides."""
    limit = gate.MANIFEST['review_boundary_contract']['max_covered_files']
    budget_errors = {}
    for count in (limit, limit + 1):
        root = tmp_path / f'files-{count}'
        state = root / '.hermes/state'
        (state / 'authority').mkdir(parents=True)
        (state / 'tasks').mkdir(parents=True)
        files = [f'f{i}.py' for i in range(count)]
        for name in files:
            (root / name).write_text('X = 1\n')
        registry = dict(schema_version=1, plan_revision='r1', approval_ref='authority/boundaries.json',
                        covered_files=files, material_ac_ids=['AC1'], boundaries=[
            dict(boundary_id='b1', review_boundary='task', task_ids=['t1'],
                 covered_files=files, material_ac_ids=['AC1'])])
        from test_route_contract_enforcement import _accepted_plan
        put(state, 'plan.json', _accepted_plan('full', implementer_id='builder', plan_revision='r1',
                                             review_boundaries=registry))
        put(state, 'authority/boundaries.json', dict(status='APPROVED', approved_by='user-authority',
                                                     plan_revision='r1',
                                                     review_registry_sha256=digest(registry)))
        (state / 'spec.md').write_text('Approved design scope\n')
        put(state, 'tasks/t1.json', dict(status='complete', plan_revision='r1', review_boundary_ids=['b1']))
        fingerprint = gate.compute_candidate_fingerprint(root, state)
        errors = []
        gate._check_review_boundaries('full', state, root, fingerprint,
                                      json.loads((state / 'plan.json').read_text()), {}, errors)
        budget_errors[count] = [e for e in errors if 'coverage budget' in e]
    assert budget_errors[limit] == []
    assert budget_errors[limit + 1], 'one file over the canonical budget must be rejected'
    assert str(limit) in budget_errors[limit + 1][0]
