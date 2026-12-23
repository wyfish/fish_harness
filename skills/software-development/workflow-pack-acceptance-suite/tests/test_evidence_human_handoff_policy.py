"""Regression checks for controller-guided policy, not an automatic retry engine."""
import re
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]


def read(name):
    return (PACK / name).read_text()


def policy():
    text = read('workflow-shared-references/references/shared-recovery-recipes.md')
    return text.split('### 4. evidence_missing\n', 1)[1].split('### 5.', 1)[0]


def test_three_failures_include_initial_attempt_and_stop_collection():
    rule = policy()
    assert 'Max attempts: 3 total collection attempts, including the initial attempt' in rule
    assert 'third consecutive failure' in rule and 'stop automated evidence collection' in rule
    assert 'not three retries after the initial attempt' in rule
    assert 'Max attempts: 2' not in rule


def test_budget_follows_item_across_agents_gates_and_restarts():
    rule = policy()
    assert 'same acceptance criterion/evidence item' in rule
    assert 'tools, agents, gates and session restarts' in rule
    assert 'renaming a cause does not reset' in rule
    assert 'Candidate drift alone does not reopen an unchanged exhausted gap' in rule
    assert 'successful valid collection resets only that item' in rule


def test_handoff_records_actual_history_and_human_verification():
    rule = policy()
    for required in ('待人工验证', 'HUMAN VERIFICATION REQUIRED', 'candidate binding',
                     'attempt history', 'output refs', 'failure reasons', 'missing evidence',
                     'concrete human verification steps', 'actual human verifier', 'observed result'):
        assert required in rule
    assert 'never invent a verifier, result or evidence' in rule


def test_pending_is_not_pass_and_resume_requires_real_change():
    rule = policy()
    assert 'not PASS, COMPLETE or a waiver' in rule
    assert 'NOT YET COMPLETE' in rule
    assert 'actual relevant condition change or explicit human instruction' in rule
    assert 'preserve prior failures' in rule
    assert 'valid evidence before resolving the gap' in rule


def test_stricter_limits_and_early_stops_are_preserved():
    rule = policy()
    assert 'stricter scenario budgets still apply' in rule
    assert 'unsafe, permission-denied or clearly impossible' in rule
    assert 'do not force three attempts' in rule
    text = read('workflow-shared-references/references/shared-recovery-recipes.md')
    assert 'evidence collection at most three total; provider at most two' in text
    assert 'evidence/provider at most two' not in text


@pytest.mark.parametrize('name', [
    'SKILL.md', 'final-verification/SKILL.md', 'independent-review/SKILL.md',
])
def test_active_entry_points_bind_budget_and_truthful_handoff(name):
    text = read(name)
    assert re.search(r'three consecutive.*(?:failures|failed)', text, re.IGNORECASE)
    assert '待人工验证' in text and 'HUMAN VERIFICATION REQUIRED' in text
    assert 'shared-recovery-recipes.md' in text
    assert 'not PASS' in text
