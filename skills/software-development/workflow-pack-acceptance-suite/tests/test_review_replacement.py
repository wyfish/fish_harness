"""AC1-3: append-only replacement fixtures are not live review signoff."""
import copy
import hashlib
import json
import pytest
from test_review_batch_aggregation import gate, setup, run, put, mutate, digest


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replacement(setup, *, role=1):
    root, state, registry = setup
    if all(name.endswith('.md') for name in registry['covered_files']):
        # Docs runtime is real candidate readback, not a fabricated successful log.
        import sys
        from test_route_contract_enforcement import _execution_record
        fingerprint = gate.compute_candidate_fingerprint(root, state)
        runtime_ref = _execution_record(state, fingerprint, 'docs-runtime', [
            sys.executable, '-c',
            "from pathlib import Path; "
            "assert Path('one.md').read_text() == '# Accepted one documentation\\n'; "
            "assert Path('two.md').read_text() == '# Accepted two documentation\\n'; "
            "print('Runtime readback confirms both accepted candidate documents')",
        ])
        for path in (state / 'reviews').glob('*.json'):
            review = json.loads(path.read_text())
            if review['review_type'] == 'independent':
                review['execution_refs']['runtime'] = runtime_ref
                put(state, str(path.relative_to(state)), review)
    old_ref = f'reviews/task-one-{role}.json'
    mutate(state, old_ref, lambda d: d.update(verdict='FAIL'))
    old_bytes = (state / old_ref).read_bytes()
    new = json.loads(old_bytes)
    new.update(review_id='fresh-review', reviewer_id='fresh-reviewer', verdict='PASS')
    put(state, 'reviews/fresh.json', new)
    if role == 1:
        mutate(state, 'reviews/task-one-2.json', lambda d: d['evidence'].update(independent_evidence_refs=['task-one-0', 'fresh-review']))
    entry = dict(schema_version=1, replacement_id='replacement-1', old_review_ref=old_ref,
        old_review_sha256=sha(state / old_ref), new_review_ref='reviews/fresh.json',
        new_review_sha256=sha(state / 'reviews/fresh.json'), boundary_id='task-one',
        review_type=new['review_type'], candidate_fingerprint=new['candidate_fingerprint'],
        plan_revision='r1', review_registry_sha256=digest(registry),
        disposition='INCONCLUSIVE', reason='Authorized complete current boundary retest; historical failure is preserved',
        authority_ref='authority/replacement-1.json')
    save(state, entry)
    return state, entry, old_bytes


def save(state, entry, entries=None):
    put(state, entry['authority_ref'], dict(status='APPROVED', approved_by='controller-authority',
        action='replace_registered_review', replacement_sha256=digest(entry),
        user_authority='Explicit user approval of repair and complete independent full boundary retest'))
    (state / 'review-replacements.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in (entries or [entry])))


@pytest.mark.parametrize('role', [1, 2, 3])
def test_authorized_replacement_preserves_history_and_all_boundaries(setup, role):
    state, entry, old = replacement(setup, role=role)
    result = run(setup)
    assert result['valid'], result['errors']
    assert (state / entry['old_review_ref']).read_bytes() == old
    assert set(result['review_boundaries']) == {'task-one', 'batch-two'}
    assert len(result['review_boundaries']['task-one']['review_ids']) == 4
    assert 'fresh-review' in result['review_boundaries']['task-one']['review_ids']


@pytest.mark.parametrize('change', ['no_authority', 'proposal', 'no_user_authority', 'self_authority',
 'reviewer_authority', 'authority_hash', 'old_hash', 'new_hash', 'missing_old', 'missing_new',
 'unknown_old', 'unknown_boundary', 'cross_boundary', 'wrong_role', 'coverage', 'ac_budget',
 'file_budget', 'count', 'stale', 'revision', 'registry', 'self_review', 'same_reviewer',
 'bad_schema', 'bad_execution', 'invalid_role_evidence', 'hidden_fail', 'missing_role',
 'duplicate', 'chain', 'cycle', 'traversal', 'superseded_new', 'same_artifact', 'bad_disposition',
 'blank_reason', 'bool_schema', 'malformed_ledger', 'unknown_fields'])
def test_replacement_fail_closed(setup, change):
    state, entry, _ = replacement(setup)
    auth = entry['authority_ref']
    if change == 'no_authority': (state / auth).unlink()
    elif change == 'proposal': mutate(state, auth, lambda d: d.update(status='PROPOSED'))
    elif change == 'no_user_authority': mutate(state, auth, lambda d: d.pop('user_authority'))
    elif change == 'self_authority': mutate(state, auth, lambda d: d.update(approved_by='builder'))
    elif change == 'reviewer_authority': mutate(state, auth, lambda d: d.update(approved_by='batch-two-0'))
    elif change == 'authority_hash': mutate(state, auth, lambda d: d.update(replacement_sha256='0'*64))
    elif change in ('old_hash', 'new_hash'):
        entry['old_review_sha256' if change == 'old_hash' else 'new_review_sha256'] = '0'*64
        save(state, entry)
    elif change in ('missing_old', 'missing_new'): (state / entry['old_review_ref' if change == 'missing_old' else 'new_review_ref']).unlink()
    elif change in ('unknown_old', 'unknown_boundary', 'wrong_role', 'traversal', 'same_artifact', 'bad_disposition', 'blank_reason', 'bool_schema', 'unknown_fields'):
        field, value = {'unknown_old':('old_review_ref','reviews/absent.json'), 'unknown_boundary':('boundary_id','unknown'),
          'wrong_role':('review_type','quality'), 'traversal':('old_review_ref','../old.json'),
          'same_artifact':('new_review_ref',entry['old_review_ref']), 'bad_disposition':('disposition','NEVER_EXISTED'),
          'blank_reason':('reason',''), 'bool_schema':('schema_version',True), 'unknown_fields':('ignore_fail',True)}[change]
        entry[field] = value
        save(state, entry)
    elif change in ('duplicate', 'chain', 'cycle'):
        extra = copy.deepcopy(entry)
        if change != 'duplicate':
            extra.update(replacement_id='replacement-2', old_review_ref=entry['new_review_ref'], old_review_sha256=entry['new_review_sha256'])
            if change == 'cycle': extra.update(new_review_ref=entry['old_review_ref'], new_review_sha256=entry['old_review_sha256'])
        save(state, entry, [entry, extra])
    elif change == 'malformed_ledger': (state / 'review-replacements.jsonl').write_text('{invalid\n')
    elif change == 'hidden_fail': mutate(state, 'reviews/batch-two-0.json', lambda d: d.update(verdict='FAIL'))
    elif change == 'missing_role': (state / 'reviews/task-one-3.json').unlink()
    elif change == 'bad_execution': mutate(state, 'evidence/run.json', lambda d: d.update(command=[]))
    else:
        updates = {'cross_boundary':dict(boundary_id='batch-two'), 'coverage':dict(task_ids=['other']),
          'ac_budget':dict(material_ac_ids=['A','B','C','D']), 'file_budget':dict(covered_files=[f'f{i}' for i in range(6)]),
          'count':dict(changed_files_count=2), 'stale':dict(candidate_fingerprint='old'), 'revision':dict(plan_revision='old'),
          'registry':dict(review_registry_sha256='old'), 'self_review':dict(reviewer_id='builder'),
          'same_reviewer':dict(reviewer_id='task-one-1'), 'bad_schema':dict(verdict='FAIL'),
          'invalid_role_evidence':dict(evidence={'logic':'todo'}), 'superseded_new':dict(status='superseded')}[change]
        mutate(state, entry['new_review_ref'], lambda d: d.update(updates))
        entry['new_review_sha256'] = sha(state / entry['new_review_ref'])
        save(state, entry)
    assert not run(setup)['valid'], change


@pytest.mark.parametrize('change', ['old_self_review', 'old_missing_verdict', 'old_unknown_verdict'])
def test_ineligible_old_review_cannot_be_hidden(setup, change):
    state, entry, _ = replacement(setup)
    updates = {'old_self_review': {'reviewer_id': 'builder'},
               'old_missing_verdict': {}, 'old_unknown_verdict': {'verdict': 'UNKNOWN'}}[change]
    mutate(state, entry['old_review_ref'], lambda d: d.pop('verdict') if change == 'old_missing_verdict' else d.update(updates))
    entry['old_review_sha256'] = sha(state / entry['old_review_ref'])
    save(state, entry)
    assert not run(setup)['valid']


def test_relative_state_api_compatible(setup, monkeypatch):
    from pathlib import Path
    root, state, _ = setup
    replacement(setup)
    monkeypatch.chdir(root)
    result = gate.check_gates('full', Path('.hermes/state'), root)
    assert result['valid'], result['errors']


def test_fail_without_ledger_remains_blocking(setup):
    state, _, _ = replacement(setup)
    (state / 'review-replacements.jsonl').unlink()
    assert not run(setup)['valid']


def test_replacement_does_not_relax_real_root_green(setup, monkeypatch):
    replacement(setup)
    monkeypatch.setattr(gate, '_replay_final_green', lambda *a: (False, 'Actual root Green evidence absent'))
    result = run(setup)
    assert not result['valid']
    assert result['checks']['final_green'] == 'FAIL'


def test_invalid_schema_is_rejected_before_execution_ref(setup, monkeypatch):
    state, entry, _ = replacement(setup)
    mutate(state, entry['new_review_ref'], lambda d: d.update(evidence={'logic':'todo'}))
    entry['new_review_sha256'] = sha(state / entry['new_review_ref'])
    save(state, entry)
    def forbidden(*a):
        raise AssertionError('Execution validation must follow valid replacement schema')
    monkeypatch.setattr(gate, '_execution_ref', forbidden)
    assert not run(setup)['valid']
