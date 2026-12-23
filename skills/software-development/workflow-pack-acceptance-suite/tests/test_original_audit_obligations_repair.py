"""Original AC1 obligations: executable negatives vs document/observation guards.

Only local synthetic contract fixtures are used: actual compile/runtime commands,
ordinary engage -> record, no force/raw signing, no live cron/business workspace.
A failing assertion is a source gap, never repaired by weakening this original AC.
Static policy checks do not attest an agent classifier, platform identity, enforced
read-only execution, measured provider savings, hard budgets or long-term recovery.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
import test_route_contract_enforcement as original

PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / 'workflow-shared-references/scripts'
sys.path.insert(0, str(SCRIPTS))
import gate_enforcer as gate
import gate_compliance as compliance
import lane_contract_validator as lane

MANIFEST = json.loads((PACK / 'workflow-shared-references/references/route-contracts.json').read_text())
DIFF = {'status': 'KNOWN', 'files': 1, 'lines': 1, 'files_list': ['source.py'], 'binary_files': []}
SECRET = original.TEST_GUARD_SECRET


def put(state, name, value):
    path = state / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) if isinstance(value, dict) else value)
    return path


def run(script, root, *args, env=None):
    return subprocess.run([sys.executable, str(script), *args], cwd=root, text=True,
                          capture_output=True, env=env or os.environ.copy(), check=False)


def engage_record(route, root, **unused):
    """Consume the real CLI nonce; read back both exact persisted targets."""
    env = {**os.environ, 'HERMES_WORKFLOW_GUARD_SECRET': SECRET,
           'HERMES_HOME': str(root / '.hermes/fixture-home')}
    tool = PACK / 'scripts/tool-guard.py'
    args = ('--route', route, '--task', 'original audit regression fixture', '--cwd', str(root))
    engaged = run(tool, root, 'engage', *args, env=env)
    assert engaged.returncode == 0, engaged.stdout + engaged.stderr
    nonce_match = re.search(r'^ROUTER_NONCE=([0-9a-f]+)$', engaged.stdout, re.M)
    assert nonce_match, engaged.stdout
    nonce = nonce_match.group(1)
    recorded = run(tool, root, 'record', *args, '--router-nonce', nonce, env=env)
    assert recorded.returncode == 0, recorded.stdout + recorded.stderr
    state = root / '.hermes/state'
    event = json.loads((state / 'lane_event.json').read_text())
    assert event['route'] == route and event['router_engagement'] == nonce[:16]
    engagement = json.loads((state / '.router_engagement').read_text())
    assert engagement['consumed'] is True and engagement['nonce'] == nonce
    return event


@pytest.fixture(autouse=True)
def fixture_secret(monkeypatch):
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', SECRET)


def signed_state(root, route):
    state = root / '.hermes/state'
    state.mkdir(parents=True)
    engage_record(route, root)
    return state


def full(root):
    # Existing helper executes source compile/runtime; replace only its raw event
    # writer with the normal paired CLI. No checker/acceptance logic is mocked.
    with patch.object(original, '_lane_event', engage_record):
        state = original._full_state(root)
    green_evidence(root, state, 'L3')
    return state


def green_evidence(root, state, level):
    """Exercise real Green replay; L4 uses a scratch-only local Git origin."""
    if level == 'L4':
        commands = [
            ['git', 'init', '-q', '-b', 'main'],
            ['git', 'add', 'source.py'],
            ['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
             'commit', '-qm', 'synthetic baseline'],
            ['git', 'clone', '-q', '--bare', str(root), str(state / 'origin.git')],
            ['git', 'remote', 'add', 'origin', str(state / 'origin.git')],
        ]
        for command in commands:
            subprocess.run(command, cwd=root, capture_output=True, check=True)
    # Retain the genuine earlier record; current/workspace get independent real runs.
    original._green_evidence(root, state, lane_id='original-audit-fixture')
    verify = json.loads((state / 'verification.json').read_text())
    dependencies = verify['dependency_context']
    fingerprint_version = verify['fingerprint_version']
    fp = gate.compute_candidate_fingerprint(root, state)
    inputs = verify['green_contract_inputs']
    if level == 'L4':
        ledger = {'schema_version': 2, 'lane_id': 'original-audit-fixture', 'scenario': 'environment_broken',
            'candidate_fingerprint': fp, 'state': 'not_needed', 'evidence_refs': ['final-tests.json']}
        put(state, 'recovery.jsonl', json.dumps(ledger) + '\n')
        inputs.update(base_branch='main', recovery_ledger_path='recovery.jsonl')
    verify.update(dependency_context=dependencies, fingerprint_version=fingerprint_version,
                  lane_id='original-audit-fixture', green_contract_inputs=inputs,
                  required_level=level, observed_level=level)
    put(state, 'verification.json', verify)


def ci(root, route, state):
    result = run(SCRIPTS / 'gate_compliance.py', root, '--route', route,
                 '--evidence', str(state), '--ci', '--json')
    return result, json.loads(result.stdout)


def assert_valid(root, route, state):
    g = gate.check_gates(route, state, root)
    assert g['valid'], g['errors']
    result, c = ci(root, route, state)
    assert result.returncode == 0 and c['compliant'], c['errors']
    return g


def hotfix(root):
    state = full(root)
    engage_record('hotfix', root)
    for path in (state / 'reviews').glob('independent*.json'):
        path.unlink()
    plan = json.loads((state / 'plan.json').read_text())
    plan.update(route='hotfix', implementer_id='fixture-implementer')
    put(state, 'plan.json', plan)
    put(state, 'context.yaml', 'route: hotfix\nincident_id: fixture-incident\nincident_severity: SEV1\n')
    put(state, 'incident-brief.md', '# Fixture incident\nBounded authorized mitigation probe.\n')
    fp = gate.compute_candidate_fingerprint(root, state)
    put(state, 'incident.json', {'incident_id': 'fixture-incident', 'severity': 'SEV1',
        'confirmed': True, 'mitigation_underway': True, 'authorized_by': 'fixture-owner'})
    put(state, 'deployment.json', {'status': 'DEPLOYED', 'candidate_fingerprint': fp,
        'deployment_ref': 'fixture-deployment', 'rollback_ref': 'fixture-rollback',
        'l4_deferred': True,
        'execution_ref': 'automated/test-evidence.json'})
    now = datetime.now(timezone.utc)
    put(state, 'regression-obligation.json', {'owner': 'fixture-owner', 'task_ref': 'fixture-regression',
        'status': 'TRACKED', 'created_at': now.isoformat(), 'due_at': (now + timedelta(hours=23)).isoformat()})
    verify = json.loads((state / 'verification.json').read_text())
    # Fix close is L2; the L4 production bar travels with the deploy/deferral.
    verify.update(required_level='L2', observed_level='L2')
    put(state, 'verification.json', verify)
    green_evidence(root, state, 'L2')
    assert_valid(root, 'hotfix', state)
    return state


def ai(root):
    state = full(root)
    engage_record('ai_release', root)
    shutil.rmtree(state / 'reviews')
    plan = json.loads((state / 'plan.json').read_text())
    plan.update(route='ai_release')
    put(state, 'plan.json', plan)
    fp = gate.compute_candidate_fingerprint(root, state)
    put(state, 'evaluations/eval.json', {'verdict': 'PASS', 'candidate_fingerprint': fp,
        'execution_ref': 'automated/test-evidence.json'})
    put(state, 'safety-gate.json', {'verdict': 'GO'})
    put(state, 'data-quality.json', {'verdict': 'PASS'})
    put(state, 'staged-rollout.json', {'status': 'VERIFIED', 'candidate_fingerprint': fp,
        'rollout_ref': 'fixture-rollout', 'monitoring_ref': 'fixture-monitor',
        'rollback_ref': 'fixture-rollback', 'execution_ref': 'automated/test-evidence.json'})
    verify = json.loads((state / 'verification.json').read_text())
    verify.update(required_level='L4', observed_level='L4')
    put(state, 'verification.json', verify)
    green_evidence(root, state, 'L4')
    assert_valid(root, 'ai_release', state)
    return state


def doc(relative):
    return (PACK / relative).read_text()


def test_route_priority_hotfix_ai_overlay(tmp_path):
    """route.priority: real hotfix exit projection, not a pretend classifier."""
    assert MANIFEST['classification_policy']['precedence'] == [
        'hotfix', 'ai_release', 'audit', 'investigation', 'exploratory', 'fast', 'lean', 'full']
    state = hotfix(tmp_path)
    with (state / 'context.yaml').open('a') as stream:
        stream.write('production_ai_behavior_change: true\n')
    result, report = ci(tmp_path, 'hotfix', state)
    assert result.returncode == 1 and not report['compliant']
    for key in ('llm_evaluation', 'safety_gate', 'data_quality', 'staged_rollout'):
        assert report['checks'][key] == 'FAIL', report
    casebook = doc('workflow-shared-references/references/route-boundary-casebook.md')
    assert re.search(r'one prompt-template.*\| ai_release \+ required implementation obligations', casebook)
    assert re.search(r'Rename one private variable.*\| fast ultra-small', casebook)


def test_route_investigation_any_is_complete_predicate():
    """route.investigation-any is an agent policy, not an executable classifier."""
    router = doc('engineering-workflow-router/SKILL.md')
    row = next(line for line in router.splitlines() if '| 4 | investigation |' in line)
    assert 'Concrete unknown root cause' in row and 'diagnosis/report is the goal' in row
    assert 'severity below' not in row.lower()
    casebook = doc('workflow-shared-references/references/route-boundary-casebook.md')
    row = next(line for line in casebook.splitlines() if 'Known N+1 query' in line)
    assert '| lean |' in row and 'Root cause is known' in row


def test_resume_eight_earliest_unresolved_policy():
    """resume.eight: primary policy visibility, no fabricated resume engine."""
    router = doc('engineering-workflow-router/SKILL.md')
    table = router.split('## Resume Diagnosis — All Eight Routes')[1].split('## Output')[0]
    rows = {match.group(1): match.group(2) for match in re.finditer(
        r'^\| (fast|exploratory|investigation|lean|full|hotfix|ai_release|audit) \| (.+) \|$', table, re.M)}
    assert set(rows) == set(MANIFEST['routes'])
    expected = {'fast': ('eligibility', 'bound local verification'),
        'exploratory': ('experiment/result evidence', 'keep/discard/next'),
        'investigation': ('evidence/report', 'separately authorized handoff'),
        'lean': ('spec-lite/approval', 'independent-review'),
        'full': ('plan/TDD-or-waiver', 'two independent reviews'),
        'hotfix': ('deployment/rollback', 'L2', 'L4', '24h obligation'),
        'ai_release': ('data PASS/registered skip', 'rollout/monitoring'),
        'audit': ('report', 'do not implement findings implicitly')}
    for route, obligations in expected.items():
        for obligation in obligations:
            assert obligation in rows[route], (route, obligation)
    assert 'earliest unresolved gate' in table
    assert 'Existing work in **any of eight routes**' in doc('claw-inspired-operator/SKILL.md')
    assert 'classification or resume' in doc('SKILL.md')


def test_stage_exit_tdd_removed_from_otherwise_valid_full(tmp_path):
    state = full(tmp_path)
    assert_valid(tmp_path, 'full', state)
    (state / 'tdd.json').unlink()
    g = gate.check_gates('full', state, tmp_path)
    l = lane.validate_lane('full', state, DIFF, stage='exit')
    result, c = ci(tmp_path, 'full', state)
    assert not g['valid'] and g['checks']['tdd'] == 'FAIL'
    assert not l['valid'] and any('TDD' in error for error in l['errors'])
    assert result.returncode == 1 and not c['compliant']
    assert g['checks']['artifact:spec.md'] == g['checks']['artifact:plan.json'] == 'PASS'


def test_compliance_fast_ci_rejects_empty_signed_evidence(tmp_path):
    state = signed_state(tmp_path, 'fast')
    result, c = ci(tmp_path, 'fast', state)
    assert c['checks']['lane_event'] == 'PASS', c['errors']
    assert result.returncode == 1 and not c['compliant']
    assert c['gates'][0]['status'] == 'FAIL' and c['failed'] == 1


@pytest.mark.parametrize('route,name', [('exploratory', 'exploratory-closeout.json'),
                                       ('investigation', 'investigation-closeout.json')])
def test_compliance_exploratory_investigation_ci(tmp_path, route, name):
    state = signed_state(tmp_path, route)
    put(state, name, {'decision': 'invalid'})
    result, c = ci(tmp_path, route, state)
    assert c['checks']['lane_event'] == 'PASS'
    assert result.returncode == 1 and not c['compliant']
    assert c['gates'][0]['status'] == 'FAIL' and c['passed'] == 0


@pytest.mark.parametrize('route', ['full', 'hotfix'])
def test_compliance_full_hotfix_no_task_projection(tmp_path, monkeypatch, route):
    monkeypatch.setattr(compliance, 'check_gates', lambda *args: {
        'valid': True, 'checks': {'tasks_complete': 'PASS (1/1)'}, 'errors': []})
    report = compliance.report_compliance(route, tmp_path)
    assert not report['compliant']
    assert {item['gate_id'] for item in report['gates']} == set(MANIFEST['routes'][route]['gates'])
    assert all(item['status'] == 'FAIL' for item in report['gates'])
    assert all('tasks_complete' not in item['checks'] for item in report['gates'])


def test_fast_no_extra_delivery_gates_controlled_docs():
    for route in ('fast', 'investigation', 'audit'):
        contract = MANIFEST['routes'][route]
        assert not contract['dual_review_roles'] and not contract['final_verification_required']
        assert 'dual-review' not in contract['gates'] and 'final-verification' not in contract['gates']
    assert 'fast never enters this gate' in doc('dual-review/SKILL.md')
    assert 'Audit may use review as a read-only capability, not an implementation exit gate' in doc('dual-review/SKILL.md')
    final = doc('final-verification/SKILL.md').split('## Canon Source')[0]
    assert 'Fast uses inline verification; exploratory/investigation/audit use registered closeout/report gates' in final
    assert 'all non-fast routes' not in doc('workflow-shared-references/references/compact-lane-context.md')
    assert 'all routes except exploratory' not in doc('workflow-shared-references/references/compact-lane-context.md')
    assert 'Adding dual-review/final-verification to fast' in doc('SKILL.md')


@pytest.mark.parametrize('reviewer', ['independent-a', 'independent-b'])
@pytest.mark.parametrize('kind,mutation', [('compile', 'ref'), ('runtime', 'ref'),
                                         ('compile', 'output'), ('runtime', 'output')])
def test_review_required_execution_whole_gate(tmp_path, reviewer, kind, mutation):
    state = full(tmp_path)
    assert_valid(tmp_path, 'full', state)
    review_path = state / 'reviews' / (reviewer + '.json')
    review = json.loads(review_path.read_text())
    if mutation == 'ref':
        review['execution_refs'].pop(kind)
        put(state, str(review_path.relative_to(state)), review)
    else:
        record = json.loads((state / review['execution_refs'][kind]).read_text())
        (state / record['output_ref']).unlink()
    result, c = ci(tmp_path, 'full', state)
    assert result.returncode == 1 and not c['compliant']
    assert c['checks']['review_integrity'] == 'FAIL'
    assert any(f'actual {kind} execution reference' in error for error in c['errors']), c


def test_review_ai_embedded_does_not_attest_identity():
    contract = MANIFEST['routes']['ai_release']
    assert contract['dual_review_roles'] == [] and contract['independent_review_count'] == 0
    assert 'embedded' in contract['review_notes']
    assert 'not platform identity authentication' in MANIFEST['evidence_assurance']
    operator = doc('claw-inspired-operator/SKILL.md')
    assert 'not platform attestation' in operator
    assert 'AI composite review is phase-embedded, not an extra gate load' in doc('dual-review/SKILL.md')


@pytest.mark.parametrize('mode', ['doc-only', 'ops-change', 'perf-only', 'data-mutation'])
def test_mode_all_documented_modes_have_closed_contract(tmp_path, mode):
    """Expected RED until source owner closes or explicitly disclaims these modes."""
    put(tmp_path, 'spec.md', '# Explicit original audit mode authority')
    put(tmp_path, 'plan.json', {'mode': mode})
    put(tmp_path, 'tdd.json', {'status': 'SKIPPED', 'waiver': {
        'reason': 'Original audit mode-specific exception', 'approved_by': 'fixture-owner'}})
    result = lane.validate_lane('full', tmp_path, DIFF, stage='implementation', mode=mode)
    assert result['valid'], f'sourcegap: {mode} cannot execute its documented mode contract: {result["errors"]}'
    assert mode in MANIFEST['modes']


def test_mode_all_refactor_no_api_waiver_and_twenty_file_boundary(tmp_path):
    put(tmp_path, 'spec.md', '# approved structure change')
    put(tmp_path, 'plan.json', {'mode': 'refactor'})
    waiver = {'status': 'SKIPPED', 'waiver': {'reason': 'structure only', 'approved_by': 'fixture-owner',
        'behavior_preserving': True, 'no_api_change': True}}
    put(tmp_path, 'tdd.json', waiver)
    assert lane.validate_lane('full', tmp_path, DIFF, stage='implementation', mode='refactor')['valid']
    waiver['waiver']['no_api_change'] = False
    put(tmp_path, 'tdd.json', waiver)
    assert not lane.validate_lane('full', tmp_path, DIFF, stage='implementation', mode='refactor')['valid']
    large = {**DIFF, 'files': 20}
    assert not lane.validate_lane('lean', tmp_path, large, mode='refactor')['valid']
    assert lane.validate_lane('full', tmp_path, large, mode='refactor')['valid']
    cases = doc('workflow-shared-references/references/route-boundary-casebook.md')
    assert re.search(r'Rename a class across 20 files.*\| full \(', cases)
    assert re.search(r'Rename a public API method.*\| lean/full standard', cases)


def test_audit_readonly_mutation_not_authorized_by_report(tmp_path):
    state = signed_state(tmp_path, 'audit')
    target = put(tmp_path, 'source.py', 'VALUE = 1\n')
    before = hashlib.sha256(target.read_bytes()).hexdigest()
    put(state, 'audit-report.json', {'scope': 'source.py', 'evidence': ['source.py inspected'],
        'findings': [], 'handoff': 'no implementation authorized', 'read_only': True,
        'source_fingerprint_before': before})
    assert_valid(tmp_path, 'audit', state)
    target.write_text('VALUE = 2\n')
    assert hashlib.sha256(target.read_bytes()).hexdigest() != before
    result, c = ci(tmp_path, 'audit', state)
    assert result.returncode == 1 and not c['compliant'], 'sourcegap: read_only metadata accepts modified source'


@pytest.mark.parametrize('case', ['decision-only', 'expired-timebox'])
def test_exploratory_closeout_requires_evidence_and_timebox(tmp_path, case):
    state = signed_state(tmp_path, 'exploratory')
    now = datetime.now(timezone.utc)
    legal = {'decision': 'discard', 'evidence': ['isolated compile/runtime experiment result'],
        'started_at': (now - timedelta(minutes=10)).isoformat(), 'ended_at': now.isoformat(),
        'no_brief': True, 'reason': 'bounded user-authorized experiment, no production delivery'}
    put(state, 'exploratory-closeout.json', legal)
    assert_valid(tmp_path, 'exploratory', state)
    if case == 'decision-only':
        illegal = {'decision': 'keep'}
    else:
        illegal = {**legal, 'decision': 'keep', 'started_at': (now - timedelta(hours=3)).isoformat()}
    put(state, 'exploratory-closeout.json', illegal)
    result, c = ci(tmp_path, 'exploratory', state)
    assert result.returncode == 1 and not c['compliant'], f'sourcegap: {case} accepted as exploratory success'


@pytest.mark.parametrize('artifact,field,check', [
    ('incident.json', 'mitigation_underway', 'incident_response'),
    ('incident.json', 'authorized_by', 'incident_response'),
    ('deployment.json', 'rollback_ref', 'deployment')])
def test_hotfix_rollback_owner_omission(tmp_path, artifact, field, check):
    state = hotfix(tmp_path)
    data = json.loads((state / artifact).read_text())
    data.pop(field)
    put(state, artifact, data)
    result, c = ci(tmp_path, 'hotfix', state)
    assert result.returncode == 1 and not c['compliant']
    assert c['checks'][check] == 'FAIL'
    assert any(item['status'] == 'FAIL' for item in c['gates'])


@pytest.mark.parametrize('artifact,check,gate_id', [
    ('evaluations/eval.json', 'llm_evaluation', 'llm-evaluation'),
    ('data-quality.json', 'data_quality', 'data-quality-review')])
def test_ai_fail_eval_data_cannot_complete(tmp_path, artifact, check, gate_id):
    state = ai(tmp_path)
    data = json.loads((state / artifact).read_text())
    data['verdict'] = 'FAIL'
    put(state, artifact, data)
    result, c = ci(tmp_path, 'ai_release', state)
    assert result.returncode == 1 and not c['compliant']
    assert c['checks'][check] == 'FAIL'
    assert next(item for item in c['gates'] if item['gate_id'] == gate_id)['status'] == 'FAIL'


@pytest.mark.parametrize('payload,rc,expected', [
    ({'clean': True, 'unauthorized_count': 0, 'overdue_obligations_count': 0}, 0, 0),
    ({'clean': False, 'unauthorized_count': 0, 'overdue_obligations_count': 0}, 1, 1),
    ({'clean': True, 'unauthorized_count': 0, 'overdue_obligations_count': 0, 'scan_error': 'fixture'}, 0, 1),
    ({'clean': True, 'unauthorized_count': 0, 'overdue_obligations_count': 0, 'state_corrupt': True}, 0, 1),
    ('not JSON', 0, 2),
    ({'clean': True, 'unauthorized_count': 0, 'overdue_obligations_count': 0}, 1, 1)])
def test_watchdog_wrapper_installed_isolated(tmp_path, payload, rc, expected):
    wrapper = Path.home() / '.hermes/scripts/workflow-watchdog-lianghua.sh'
    text = wrapper.read_text()
    # Exact installed wrapper logic, only its business target is redirected.
    match = re.search(r'^REPO="[^"]+"$', text, re.M)
    assert match, 'fixture adapter must not silently miss the business target'
    text = text[:match.start()] + f'REPO="{tmp_path / "repo"}"' + text[match.end():]
    isolated = put(tmp_path, 'wrapper.sh', text)
    serialized = json.dumps(payload) if isinstance(payload, dict) else payload
    put(tmp_path, '.hermes/scripts/workflow-watchdog.py',
        'import sys\nprint(' + repr(serialized) + ')\nsys.exit(' + repr(rc) + ')\n')
    bin_dir = tmp_path / 'bin'
    notify = put(bin_dir, 'osascript', '#!/bin/sh\nprintf "notified\\n" >> "$HOME/notification.log"\n')
    notify.chmod(0o755)
    result = subprocess.run(['bash', str(isolated)], cwd=tmp_path, text=True, capture_output=True,
        env={**os.environ, 'HOME': str(tmp_path), 'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']})
    assert result.returncode == expected, result.stdout + result.stderr
    if expected == 0:
        assert result.stdout == '' and not (tmp_path / 'notification.log').exists()
    elif expected == 1:
        assert serialized in result.stdout and (tmp_path / 'notification.log').read_text() == 'notified\n'
    else:
        assert 'invalid report' in result.stderr


def test_efficiency_context_no_implicit_bundle_or_cost_claim():
    """Static load-policy regression; excludes empirical ROI, not original AC."""
    policy = doc('workflow-shared-references/references/runtime-load-policy.md')
    assert 'on-demand index' in policy and 'not** an implicit instruction' in policy
    assert 'real token/runtime savings require separate measurement' in policy
    shared = doc('workflow-shared-references/SKILL.md')
    assert 'Every skill loads the global canon from `workflow-shared-references` implicitly.' not in shared, \
        'sourcegap: implicit full-load wording contradicts lazy index policy'


def test_efficiency_canon_whole_tree_and_no_competing_gates():
    reviewer = doc('independent-review/SKILL.md')
    output = reviewer.split('## Output')[1].split('## Handoff')[0]
    # Reviewers declare the scope; the gate stamps both fingerprints (no hand-copied hashes),
    # and the whole-tree binding stays mandatory at final verification.
    assert 'covered_files: <reviewed scope; the gate stamps both fingerprints>' in output
    assert '--stamp-review' in reviewer
    assert 'candidate_fingerprint' in doc('final-verification/SKILL.md')
    assert '<HEAD + diff hash>' not in output
    assert 'fingerprint matches current HEAD' not in reviewer
    assert 'Do NOT hand-roll a fingerprint' in reviewer
    for path in ('SKILL.md', 'claw-inspired-operator/SKILL.md', 'engineering-workflow-router/SKILL.md',
                 'workflow-shared-references/references/compact-lane-context.md'):
        text = doc(path)
        assert 'route-contracts.json' in text
        assert 'all non-fast routes' not in text and 'all routes except exploratory' not in text


def test_efficiency_dispatch_wrapper_owns_one_validator_per_invocation(tmp_path):
    scripts = tmp_path / 'autonomous-multi-agent/scripts'
    scripts.mkdir(parents=True)
    wrapper = scripts / 'dispatch-check.sh'
    wrapper.write_text(doc('autonomous-multi-agent/scripts/dispatch-check.sh'))
    # Test doubles only observe invocation count/argv; real wrapper is exercised.
    for name in ('plan_guardrail.py', 'pre_dispatch_validator.py'):
        put(scripts, name, 'import json,sys\nfrom pathlib import Path\n'
            'with Path(' + repr(str(tmp_path / 'calls.jsonl')) + ').open("a") as f: '
            'f.write(json.dumps(sys.argv) + "\\n")\n')
    plan = put(tmp_path, 'plan.json', {'tasks': []})
    for phase in ('1', '2'):
        result = subprocess.run(['bash', str(wrapper), str(plan), '--phase', phase],
                                cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    calls = [json.loads(line) for line in (tmp_path / 'calls.jsonl').read_text().splitlines()]
    validator = [call for call in calls if call[0].endswith('pre_dispatch_validator.py')]
    guardrail = [call for call in calls if call[0].endswith('plan_guardrail.py')]
    assert len(validator) == len(guardrail) == 2
    assert [call[-1] for call in validator] == ['1', '2']
    skill = doc('autonomous-multi-agent/SKILL.md')
    assert 'do not call the same validator again' in skill
    assert 'rerun only after changed inputs/repair' in skill


def test_efficiency_cache_io_observation_keeps_fresh_identity(tmp_path):
    """Observation only: no reference-integrity cache service/IO ROI is claimed.

    Original finding suggested possible caching; it did not establish that an
    implementation exists or that reducing fresh verdict hashes is acceptable.
    The no-cache policy and actual byte mutation sensitivity are tested instead.
    """
    policy = doc('claw-inspired-operator/SKILL.md')
    assert 'Structural integrity/self-tests belong to the pack audit or changed-canon diagnosis' in policy
    assert 'not repeated before every task' in policy
    final = doc('final-verification/SKILL.md')
    assert 'immediately before any verdict-dependent side effect' in final
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    source = put(tmp_path, 'source.py', 'VALUE = 1\n')
    before = gate.compute_candidate_fingerprint(tmp_path, state)
    assert gate.compute_candidate_fingerprint(tmp_path, state) == before
    metadata = source.stat()
    source.write_text('VALUE = 2\n')
    os.utime(source, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
    assert source.stat().st_size == metadata.st_size
    assert gate.compute_candidate_fingerprint(tmp_path, state) != before


def test_efficiency_telemetry_explicit_nonclaims():
    """Observation guard: no fabricated provider tokens, ROI or recovery data."""
    architecture = doc('LOW_TOKEN_ARCHITECTURE.md')
    assert 'No measured token-billing reduction is claimed' in architecture
    assert 'not a token-billing benchmark' in architecture
    assert 'not an asynchronous recovery service' in architecture
    multi = doc('autonomous-multi-agent/SKILL.md')
    assert 'savings estimates are not measured real token reductions' in multi
    assert 'no agent spawning' in multi
    assert 'not a durable distributed async runtime' in multi
    assert 'NOT automatic' in multi
    assert 'No background recovery engine is implied' in doc('claw-inspired-operator/SKILL.md')
    assert not re.search(r'(?i)(?:measured|guaranteed)\s+40\s*%.*(?:saving|reduction)', architecture + multi)
