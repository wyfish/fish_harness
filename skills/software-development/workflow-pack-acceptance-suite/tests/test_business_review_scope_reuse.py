"""Real registry validation fixtures, not platform reviewer authentication or signoff."""
import pytest
from test_review_batch_aggregation import gate, mutate, run, setup


def reuse_reviewers(case):
    _, state, registry = case
    for boundary in registry['boundaries']:
        bid = boundary['boundary_id']
        for index, identity in enumerate(('reviewer-one', 'reviewer-two', 'reviewer-two', 'reviewer-two')):
            mutate(state, f'reviews/{bid}-{index}.json', lambda d, identity=identity: d.update(reviewer_id=identity))


def test_full_reuses_two_real_reviewers_across_boundaries_and_verdict_roles(setup):
    reuse_reviewers(setup)
    result = run(setup)
    assert result['valid'], result['errors']
    assert set(result['review_boundaries']) == {'task-one', 'batch-two'}
    assert all(boundary['status'] == 'PASS' for boundary in result['review_boundaries'].values())
    assert gate.contract_identity_rule('full') == 'independent_distinct'


@pytest.mark.parametrize('change', ['same_independent', 'implementer', 'missing_independent',
                                    'missing_acceptance', 'missing_quality', 'scope', 'duplicate_artifact',
                                    'approval_reviewer', 'approval_implementer', 'final_reviewer', 'final_implementer'])
def test_reused_reviewers_preserve_every_boundary_gate(setup, change):
    reuse_reviewers(setup)
    _, state, _ = setup
    target = 'reviews/task-one-0.json'
    if change == 'same_independent':
        mutate(state, 'reviews/task-one-1.json', lambda d: d.update(reviewer_id='reviewer-one'))
    elif change == 'implementer':
        mutate(state, target, lambda d: d.update(reviewer_id='builder'))
    elif change.startswith('missing_'):
        index = {'missing_independent': 0, 'missing_acceptance': 2, 'missing_quality': 3}[change]
        (state / f'reviews/task-one-{index}.json').unlink()
    elif change == 'scope':
        mutate(state, target, lambda d: d.update(covered_files=['two.py']))
    elif change == 'duplicate_artifact':
        mutate(state, target, lambda d: d.update(review_id='batch-two-0'))
    elif change.startswith('approval_'):
        identity = 'builder' if change == 'approval_implementer' else 'reviewer-one'
        mutate(state, 'authority/boundaries.json', lambda d: d.update(approved_by=identity))
    else:
        identity = 'builder' if change == 'final_implementer' else 'reviewer-one'
        mutate(state, 'verification.json', lambda d: d.update(verifier_id=identity))
    assert not run(setup)['valid'], change


def test_all_distinct_handler_still_rejects_cross_boundary_identity_reuse(setup, monkeypatch):
    # Check the stricter handler without changing the selected full canon.
    original = gate.contract_identity_rule
    monkeypatch.setattr(gate, 'contract_identity_rule', lambda route: 'all_distinct' if route == 'full' else original(route))
    _, state, _ = setup
    mutate(state, 'reviews/task-one-0.json', lambda d: d.update(reviewer_id='batch-two-0'))
    result = run(setup)
    assert not result['valid']
    assert any('distinct across all boundaries' in error for error in result['errors'])


def test_hotfix_identity_rule_remains_all_distinct():
    assert gate.contract_identity_rule('hotfix') == 'all_distinct'
    assert gate.identity_rule_errors('all_distinct', ['reviewer', 'reviewer'], [])
