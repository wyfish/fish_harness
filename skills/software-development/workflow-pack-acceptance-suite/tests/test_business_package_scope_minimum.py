"""Native L2 package evidence does not require unused L3 plan metadata."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from green_fixture_helpers import candidate_command, configure_scope, capture_evidence
from test_business_green_scope import green


@pytest.fixture
def package_candidate(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    monkeypatch.setenv('TMPDIR', '/Users/yuwang/.hermes/cache/scratch')
    root = tmp_path / 'candidate'; root.mkdir()
    state = root / '.hermes/state'; state.mkdir(parents=True)
    (root / 'app.py').write_text('value = 1\n')
    candidate_command(root)
    command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-v']
    configure_scope(root, state, command)
    plan = json.loads((state / 'plan.json').read_text())
    plan['verification_scope'].pop('workspace')
    plan['verification_scope'].pop('cross_package_checks')
    (state / 'plan.json').write_text(json.dumps(plan))
    current = state / 'current.json'
    evidence = capture_evidence(current, root, command, state=state)
    assert evidence['exit_code'] == 0
    assert (evidence['machine']['total'], evidence['machine']['passed']) == (3, 3)
    return root, state, plan, current


def evaluate(candidate, level):
    root, state, _, current = candidate
    return green.evaluate_contract(level, str(current), None, 'main', None,
                                   candidate_root=root, state_dir=state)


def test_l2_only_packages_is_satisfied_by_three_actual_candidate_tests(package_candidate):
    result = evaluate(package_candidate, 'L2')
    print(json.dumps(dict(scenario='minimal-package-only-L2', result=result)))
    assert result['verdict'] == 'SATISFIED', result
    assert result['observed_level'] == 'L2'
    assert result['requirements']['package_scope'] == 'PASS'
    assert result['requirements']['workspace_evidence'] == 'N/A'
    assert result['requirements']['cross_package_checks'] == 'N/A'


def test_same_package_only_input_cannot_satisfy_l3(package_candidate):
    result = evaluate(package_candidate, 'L3')
    assert result['verdict'] == 'UNSATISFIED', result
    assert result['requirements']['package_scope'] == 'FAIL'
    assert 'workspace/cross-package scope missing' in result['requirement_details']['package_scope']


def test_private_scope_default_still_requires_complete_l3_shape(package_candidate):
    root, state, _, _ = package_candidate
    with pytest.raises(ValueError, match='workspace/cross-package scope missing'):
        green._accepted_scope(root, state)


@pytest.mark.parametrize('mutation', ['missing-packages', 'missing-approval', 'self-approval', 'missing-implementer',
                                     'missing-revision', 'unapproved', 'selected-subset', 'unsupported-runner', 'unsafe-cwd'])
def test_package_minimum_keeps_complete_scope_and_independent_owner_gates(package_candidate, mutation):
    root, state, plan, current = package_candidate
    if mutation == 'missing-packages': plan['verification_scope'].pop('packages')
    elif mutation == 'missing-approval': plan.pop('approved_by')
    elif mutation == 'self-approval': plan['approved_by'] = plan['implementer_id']
    elif mutation == 'missing-implementer': plan.pop('implementer_id')
    elif mutation == 'missing-revision': plan.pop('plan_revision')
    elif mutation == 'unapproved': plan['approval_state'] = 'pending'
    elif mutation == 'selected-subset':
        plan['verification_scope']['packages'][0]['command'] = [sys.executable, '-B', '-m', 'unittest', '-v',
                                                                'test_candidate_fixture.CandidateTests.test_first_candidate_assertion']
    elif mutation == 'unsupported-runner':
        plan['verification_scope']['packages'][0]['command'] = [sys.executable, '-c', "print('three tests passed')"]
    elif mutation == 'unsafe-cwd': plan['verification_scope']['packages'][0]['cwd'] = str(root.parent)
    (state / 'plan.json').write_text(json.dumps(plan))
    result = evaluate(package_candidate, 'L2')
    assert result['verdict'] == 'UNSATISFIED', result
    assert result['requirements']['package_scope'] == 'FAIL', result
