"""Accepted plan, not reviewer scope, owns business coverage; local fixtures only."""
import json
import pytest
from test_route_contract_enforcement import _full_state, TEST_GUARD_SECRET
from test_review_batch_aggregation import gate, setup, run, put, mutate, digest
from test_review_replacement import replacement, save, sha


def accepted(ids):
    return [dict(id=ac, text=f'The accepted {ac} invariant remains true',
                 source_ref=f'spec.md#user-request:{ac}') for ac in ids]


def full_packet(tmp_path, monkeypatch):
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    state = _full_state(tmp_path)
    plan = json.loads((state / 'plan.json').read_text())
    plan.update(approved_by='user', plan_revision='accepted-r1',
                acceptance_criteria=accepted(['AC1', 'AC2']))
    put(state, 'plan.json', plan)
    mutate(state, 'tasks/task.json', lambda d: d.update(plan_revision='accepted-r1'))
    for path in (state / 'reviews').glob('*.json'):
        review = json.loads(path.read_text())
        review.update(plan_revision='accepted-r1', acceptance_criteria_count=2,
                      covered_ac_ids=['AC1', 'AC2'],
                      per_ac_verdict={ac: dict(status='met', evidence='Real runtime output confirms the accepted invariant')
                                      for ac in ['AC1', 'AC2']})
        put(state, str(path.relative_to(state)), review)
    return state


def test_complete_accepted_full_packet_passes(tmp_path, monkeypatch):
    state = full_packet(tmp_path, monkeypatch)
    result = gate.check_gates('full', state, tmp_path)
    assert result['checks']['review_integrity'] == 'PASS', result['errors']
    assert result['valid'], result['errors']


@pytest.mark.parametrize('change', ['omitted', 'invented', 'count', 'bool_count',
                                    'duplicate_declaration', 'unknown'])
def test_nonregistry_cannot_shrink_or_lie_about_accepted_criteria(tmp_path, monkeypatch, change):
    state = full_packet(tmp_path, monkeypatch)
    for path in (state / 'reviews').glob('independent-*.json'):
        review = json.loads(path.read_text())
        if change == 'omitted':
            review['per_ac_verdict'].pop('AC2')
            review['covered_ac_ids'] = ['AC1']
        elif change == 'invented':
            review['per_ac_verdict']['EXTRA'] = review['per_ac_verdict'].pop('AC2')
            review['covered_ac_ids'] = ['AC1', 'EXTRA']
        elif change == 'count': review['acceptance_criteria_count'] = 1
        elif change == 'bool_count': review['acceptance_criteria_count'] = True
        elif change == 'duplicate_declaration': review['covered_ac_ids'] = ['AC1', 'AC2', 'AC2']
        else: review['per_ac_verdict']['AC2']['status'] = 'unknown'
        put(state, str(path.relative_to(state)), review)
    result = gate.check_gates('full', state, tmp_path)
    assert result['checks']['review_integrity'] == 'FAIL', result['errors']


@pytest.mark.parametrize('change', ['missing_basis', 'missing_source', 'blank_source',
                                    'duplicate_id', 'missing_approval', 'self_approval', 'missing_revision'])
def test_missing_or_unaccepted_basis_fails_actual_gate(tmp_path, monkeypatch, change):
    state = full_packet(tmp_path, monkeypatch)
    def alter(plan):
        if change == 'missing_basis': plan.pop('acceptance_criteria')
        elif change == 'missing_source': plan['acceptance_criteria'][1].pop('source_ref')
        elif change == 'blank_source': plan['acceptance_criteria'][1]['source_ref'] = '  '
        elif change == 'duplicate_id': plan['acceptance_criteria'][1]['id'] = 'AC1'
        elif change == 'missing_approval': plan.pop('approved_by')
        elif change == 'self_approval': plan['approved_by'] = plan['implementer_id']
        else: plan.pop('plan_revision')
    mutate(state, 'plan.json', alter)
    result = gate.check_gates('full', state, tmp_path)
    assert result['checks']['review_integrity'] == 'FAIL', result['errors']


def registry_basis(setup):
    _, state, _ = setup
    mutate(state, 'plan.json', lambda d: d.update(approved_by='user',
                                                acceptance_criteria=accepted(['AC1', 'AC2'])))
    return state


@pytest.mark.parametrize('change', ['narrowed', 'extra', 'missing_source'])
def test_registry_cannot_replace_accepted_root_basis(setup, change):
    state = registry_basis(setup)
    if change == 'missing_source':
        mutate(state, 'plan.json', lambda d: d['acceptance_criteria'][1].pop('source_ref'))
    else:
        # Internally valid registry/reviewer coverage still cannot alter accepted AC.
        mutate(state, 'plan.json', lambda d: d['acceptance_criteria'].append(accepted(['AC3'])[0])
               if change == 'narrowed' else d['acceptance_criteria'].pop())
    result = run(setup)
    assert result['checks']['review_integrity'] == 'FAIL', result['errors']


def docs_replacement(setup):
    root, state, registry = setup
    registry_basis(setup)
    for stem in ('one', 'two'):
        (root / f'{stem}.py').unlink()
        (root / f'{stem}.md').write_text(f'# Accepted {stem} documentation\n')
    registry['covered_files'] = ['one.md', 'two.md']
    for boundary in registry['boundaries']:
        boundary['covered_files'] = [name.replace('.py', '.md') for name in boundary['covered_files']]
    fingerprint = gate.compute_candidate_fingerprint(root, state)
    mutate(state, 'plan.json', lambda d: d.update(review_boundaries=registry))
    mutate(state, 'authority/boundaries.json', lambda d: d.update(review_registry_sha256=digest(registry)))
    mutate(state, 'verification.json', lambda d: d.update(candidate_fingerprint=fingerprint, review_registry_sha256=digest(registry)))
    for ref in ('evidence/run.json', 'evidence/checks.json'):
        mutate(state, ref, lambda d: d.update(candidate_fingerprint=fingerprint))
    for path in (state / 'reviews').glob('*.json'):
        review = json.loads(path.read_text())
        review.update(covered_files=registry['boundaries'][0 if review['boundary_id'] == 'task-one' else 1]['covered_files'],
                      candidate_fingerprint=fingerprint, review_registry_sha256=digest(registry))
        if review['review_type'] == 'independent':
            review['evidence'].pop('compile')
            review['execution_refs'].pop('compile')
        put(state, str(path.relative_to(state)), review)
    return replacement(setup)


def test_docs_only_replacement_uses_same_compile_exemption(setup):
    state, entry, old = docs_replacement(setup)
    result = run(setup)
    assert result['valid'], result['errors']
    assert (state / entry['old_review_ref']).read_bytes() == old


def test_source_disguised_as_docs_replacement_still_requires_compile(setup, monkeypatch):
    docs_replacement(setup)
    monkeypatch.setattr(gate, '_actual_buildable_changes', lambda *a: ['hidden.py'])
    assert not run(setup)['valid']
