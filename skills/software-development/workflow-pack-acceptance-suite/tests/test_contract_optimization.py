"""Stage and fail-closed contract regressions; fixtures are not execution proof."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
import hashlib
from datetime import datetime, timedelta, timezone

PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / 'workflow-shared-references/scripts'
sys.path.insert(0, str(SCRIPTS))
import lane_contract_validator as lane
import gate_enforcer as gate
import gate_compliance as compliance

spec = importlib.util.spec_from_file_location('permission_contract_test', PACK / 'fast-path-execution/scripts/permission_enforcer.py')
permission = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(permission)


def put(state, name, data):
    path = state / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) if isinstance(data, dict) else data)
    return path


def test_classification_does_not_require_future_artifacts(tmp_path):
    for route in ('full', 'lean', 'ai_release'):
        result = lane.validate_lane(route, tmp_path, {'files': 0, 'lines': 0, 'files_list': [], 'status': 'KNOWN'})
        assert result['valid'], result['errors']


def test_implementation_requires_design_plan(tmp_path):
    assert not lane.validate_lane('full', tmp_path, {'files': 0, 'lines': 0, 'files_list': []}, stage='implementation')['valid']


def test_git_failure_is_unknown(monkeypatch):
    monkeypatch.setattr(lane.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 128, '', 'not a repository'))
    assert lane._get_git_diff_stats()['status'] == 'UNKNOWN'
    assert permission.evaluate(permission.auto_infer())[1]


def test_truthy_strings_are_not_permissions():
    assert permission.evaluate({key: 'false' for key in permission.CHECKS})[1]


def test_git_untracked_and_binary_count(tmp_path, monkeypatch):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    subprocess.run(['git', '-C', str(tmp_path), '-c', 'user.name=Tests', '-c', 'user.email=tests@example.invalid', 'commit', '--allow-empty', '-qm', 'fixture'], check=True)
    put(tmp_path, 'auth/new.py', 'x=1\n' * 100)
    put(tmp_path, 'image.bin', '\x00binary')
    monkeypatch.chdir(tmp_path)
    stats = lane._get_git_diff_stats()
    assert stats['files'] == 2 and stats['lines'] >= 100
    assert stats['binary_files'] == ['image.bin']
    assert not lane.validate_lane('fast', tmp_path, stats)['valid']
    assert permission.evaluate(permission.auto_infer(tmp_path))[1]


def test_compliance_cannot_project_tasks_to_unrelated_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(compliance, 'check_gates', lambda *args: {'valid': True, 'checks': {'tasks_complete': 'PASS (1/1)'}, 'errors': []})
    report = compliance.report_compliance('ai_release', tmp_path)
    assert not report['compliant']
    assert all(item['status'] == 'FAIL' for item in report['gates'])


def test_empty_fast_cannot_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, '_validate_lane_event', lambda *args: None)
    result = gate.check_gates('fast', tmp_path, tmp_path)
    assert not result['valid']
    assert result['gate_results']['fast-path-execution']['status'] == 'FAIL'


def test_unknown_investigation_handoff_rejected():
    assert gate._validate_investigation_closeout({'decision': 'handoff', 'diagnosis': 'Observed parser boundary failure', 'evidence': ['real log excerpt'], 'handoff_target': 'invented-lane'})


def test_registered_markdown_audit(tmp_path):
    put(tmp_path, 'audit-report.md', '# Scope\nParser audit\n## Evidence\nsource.py:1 inspected\n## Findings\nNo issues in bounded scope\n## Handoff\nNo implementation authorized\n')
    assert gate._validate_audit_report(tmp_path) is None


def test_ai_no_go_and_missing_rollout_block(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, '_validate_lane_event', lambda *args: None)
    put(tmp_path, 'evaluations/eval.json', {'verdict': 'PASS'})
    put(tmp_path, 'safety-gate.md', '# Safety\nNO-GO\n')
    put(tmp_path, 'data-quality.md', '# Data\nPASS\n')
    result = gate.check_gates('ai_release', tmp_path, tmp_path)
    assert result['checks']['safety_gate'].startswith('FAIL')
    assert result['checks']['staged_rollout'].startswith('FAIL')


def test_hotfix_missing_incident_deploy_obligation_block(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, '_validate_lane_event', lambda *args: None)
    put(tmp_path, 'incident-brief.md', '# Incident\nnot confirmed\n')
    result = gate.check_gates('hotfix', tmp_path, tmp_path)
    assert all(result['checks'][key].startswith('FAIL') for key in ('incident_response', 'deployment', 'regression_obligation'))


def test_no_data_skip_structured(tmp_path):
    put(tmp_path, 'release-packet.json', {'data_quality': {'status': 'SKIPPED', 'reason': 'No data artifacts changed', 'no_data_artifacts_changed': True}})
    put(tmp_path, 'evaluations/eval.json', {'verdict': 'PASS'})
    put(tmp_path, 'safety-gate.md', '# Safety\nGO\n')
    assert lane.validate_lane('ai_release', tmp_path, {'files': 0, 'lines': 0, 'files_list': []}, stage='release')['valid']


def test_refactor_mode_requires_structured_waiver(tmp_path):
    put(tmp_path, 'spec.md', '# Approved structure-preserving refactor')
    put(tmp_path, 'plan.json', {'mode': 'refactor'})
    diff = {'files': 0, 'lines': 0, 'files_list': []}
    assert not lane.validate_lane('full', tmp_path, diff, stage='implementation')['valid']
    put(tmp_path, 'tdd.json', {'status': 'SKIPPED', 'waiver': {'reason': 'Pure structure-only change', 'approved_by': 'user', 'behavior_preserving': True, 'no_api_change': True}})
    assert lane.validate_lane('full', tmp_path, diff, stage='implementation')['valid']


def test_review_typed_evidence_and_unexecuted_text():
    assert gate._substantive_evidence({'type': 'logic', 'summary': 'Parser boundary invariant checked against source'})
    assert not gate._substantive_evidence('fixture not executed compiler result claimed')


def test_b2_projection_matrix():
    from route_contracts import load_route_contracts, resolve_mode_contract
    manifest = load_route_contracts()
    script = SCRIPTS / 'generate_required_commands.py'
    for route in manifest['routes']:
        for stage in manifest['stages']:
            for mode in manifest['modes']:
                try:
                    contract = resolve_mode_contract(route, mode, stage, manifest)
                except ValueError:
                    continue
                run = subprocess.run([sys.executable, '-B', str(script), '--route', route,
                                      '--stage', stage, '--mode', mode, '--json'], capture_output=True, text=True)
                assert run.returncode == 0, (route, stage, mode, run.stderr)
                result = json.loads(run.stdout)
                assert result['verdict'] == 'GENERATED'
                assert result['execution_status'] == 'NOT_EXECUTED'
                assert result['required_artifacts'] == contract['stage_artifacts'][stage]
                assert result['mode_obligations'] == contract['obligations']
                assert result['unresolved']
                expected = contract['gates'] if stage == 'exit' else [] if stage == 'classification' else None
                if expected is not None:
                    assert result['selected_gates'] == expected
                assert list(result['selected_checks']) == result['selected_gates']
                for g, checks in result['selected_checks'].items():
                    assert checks and all(c in contract['gate_checks'][g] for c in checks)
                if stage == 'exit':
                    assert result['selected_checks'] == contract['gate_checks']
                if route == 'full' and stage == 'implementation':
                    assert result['selected_checks'] == {'design-spec': ['artifact:spec.md'], 'task-planning': ['artifact:plan.json', 'tdd']}
                if route == 'ai_release' and stage == 'release':
                    assert result['selected_gates'] == ['llm-evaluation', 'safety-gate', 'data-quality-review']
                if route == 'hotfix' and stage == 'implementation':
                    assert result['selected_checks'] == {'incident-response': ['incident_response'], 'hotfix-execution': ['artifact:incident-brief.md']}
                if route == 'fast':
                    assert not any('independent-review' in c or 'final-verification' in c or 'run-pack-audit' in c for c in result['commands'])
                assert not any('check_capability_matrix' in c for c in result['commands'])


def test_full_exit_projects_one_native_owner():
    from generate_required_commands import project
    result = project('full', 'exit', 'standard', '/evidence', '/candidate', 'repair')
    assert len(result['commands']) == 1
    command = result['commands'][0]
    assert 'gate_enforcer.py' in command and '--outputs /evidence' in command
    assert '--candidate-root /candidate' in command and '--verifier-id' in command
    assert result['execution_status'] == 'NOT_EXECUTED'
    assert result['selected_gates'] == gate.ROUTES['full']['gates']


def test_native_full_exit_preserves_registered_mode_readiness(tmp_path, monkeypatch):
    from test_route_contract_enforcement import _full_state, TEST_GUARD_SECRET
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    state = _full_state(tmp_path)
    original = json.loads((state / 'plan.json').read_text())
    for mode in ('ultra', 'bogus', ' standard', None, []):
        put(state, 'plan.json', dict(original, mode=mode))
        assert not gate.check_gates('full', state, tmp_path)['valid'], mode
    for mode in ('standard', 'doc-only', 'ops-change', 'perf-only', 'data-mutation'):
        put(state, 'plan.json', dict(original, mode=mode))
        assert gate.check_gates('full', state, tmp_path)['valid'], mode


def test_single_boundary_full_rejects_identity_overlap_and_inflated_level(tmp_path, monkeypatch):
    from test_route_contract_enforcement import _full_state, TEST_GUARD_SECRET
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    state = _full_state(tmp_path)
    assert gate.check_gates('full', state, tmp_path)['valid']
    original = (state / 'verification.json').read_text()
    verify = json.loads(original)
    verify['verifier_id'] = 'independent-a'
    put(state, 'verification.json', verify)
    assert not gate.check_gates('full', state, tmp_path)['valid']
    verify = json.loads(original)
    verify['observed_level'] = 'L4'
    put(state, 'verification.json', verify)
    assert not gate.check_gates('full', state, tmp_path)['valid']
    put(state, 'verification.json', original)
    plan = json.loads((state / 'plan.json').read_text())
    plan['approved_by'] = 'independent-a'
    put(state, 'plan.json', plan)
    assert not gate.check_gates('full', state, tmp_path)['valid']


def test_b2_literal_tokens_and_legacy_cli():
    script = SCRIPTS / 'generate_required_commands.py'
    for args in (['--route', ' fast'], ['--route', 'bogus'], ['--route', 'fast', '--stage', 'Exit'],
                 ['--route', 'full', '--mode', 'ultra'], ['--route', 'fast', '--mode', 'standard']):
        assert subprocess.run([sys.executable, '-B', str(script), *args], capture_output=True).returncode != 0
    run = subprocess.run([sys.executable, '-B', str(script), '--route', 'fast', '--json'], capture_output=True, text=True)
    assert run.returncode == 0
    result = json.loads(run.stdout)
    assert result['mode'] == 'normal' and isinstance(result['commands'], list)
    assert any('tool-guard.py engage' in c for c in result['commands'])
    assert any('tool-guard.py record' in c for c in result['commands'])
    assert 'router_nonce' in result['unresolved'] and 'targeted_validation' in result['unresolved']


def test_p1u_missing_normal_assertions_failclosed(tmp_path):
    flags = {key: True for key in permission.CHECKS if key not in {'no_default_change', 'no_ops_signal'}}
    for value in ('MISSING', None, 'UNKNOWN', 'false', 0):
        payload = dict(flags)
        if value != 'MISSING':
            payload.update(no_default_change=value, no_ops_signal=value)
        failed = permission.evaluate(payload, mode='normal')[1]
        assert {x['check'] for x in failed} == {'no_default_change', 'no_ops_signal'}
    payload_file = put(tmp_path, 'missing.json', flags)
    run = subprocess.run([sys.executable, '-B', str(PACK / 'fast-path-execution/scripts/permission_enforcer.py'),
                          '--mode', 'normal', '--from-json', str(payload_file)], capture_output=True, text=True)
    assert run.returncode == 1 and json.loads(run.stdout)['verdict'] == 'DENIED'
    # Omitted CLI flags are not explicit false assertions either.
    cli = [f'--{key.replace("_", "-")}' for key in flags]
    run = subprocess.run([sys.executable, '-B', str(PACK / 'fast-path-execution/scripts/permission_enforcer.py'),
                          '--mode', 'normal', *cli], capture_output=True, text=True)
    assert run.returncode == 1


def test_normal_fast_and_ultra_distinct():
    flags = {key: True for key in permission.CHECKS}
    flags['no_ops_signal'] = False
    flags['no_default_change'] = False
    assert not permission.evaluate(flags, mode='normal')[1]
    assert permission.evaluate(flags, mode='ultra')[1]


def executed_record(state, fingerprint, name='automated/runtime.json'):
    command = [sys.executable, '-c', 'values = [0, 1, 2]; assert sum(values) == 3; assert values[0] == 0; print("Runtime zero and aggregate boundary assertions completed successfully")']
    result = subprocess.run(command, capture_output=True, check=True)
    output = put(state, 'automated/runtime.txt', result.stdout.decode())
    return put(state, name, {'command': command, 'exit_code': result.returncode, 'candidate_fingerprint': fingerprint, 'output_ref': 'automated/runtime.txt', 'output_sha256': hashlib.sha256(output.read_bytes()).hexdigest()})


def test_fast_real_execution_and_candidate_binding(tmp_path, monkeypatch):
    state = tmp_path / '.hermes/state'
    state.mkdir(parents=True)
    from test_route_contract_enforcement import TEST_GUARD_SECRET, _lane_event
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', TEST_GUARD_SECRET)
    _lane_event('fast', tmp_path)
    fingerprint = gate.compute_candidate_fingerprint(tmp_path, state)
    executed_record(state, fingerprint)
    put(state, 'fast-verification.json', {'mode': 'normal', 'observed_level': 'L1', 'verdict': 'SATISFIED', 'candidate_fingerprint': fingerprint, 'execution_ref': 'automated/runtime.json'})
    assert gate.check_gates('fast', state, tmp_path)['valid']
    put(state, 'automated/runtime.txt', 'changed artifact must not remain accepted')
    assert not gate.check_gates('fast', state, tmp_path)['valid']


def test_execution_ref_traversal_and_wrong_fingerprint(tmp_path):
    executed_record(tmp_path, 'candidate')
    assert gate._execution_ref(tmp_path, 'automated/runtime.json', 'candidate')
    assert not gate._execution_ref(tmp_path, '../automated/runtime.json', 'candidate')
    assert not gate._execution_ref(tmp_path, 'automated/runtime.json', 'other')


def test_ai_skip_is_visible_gate_result(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, '_validate_lane_event', lambda *args: None)
    put(tmp_path, 'release-packet.json', {'data_quality': {'status': 'SKIPPED', 'reason': 'No data artifacts changed', 'no_data_artifacts_changed': True}})
    result = gate.check_gates('ai_release', tmp_path, tmp_path)
    assert result['gate_results']['data-quality-review']['status'] == 'SKIPPED'
    assert not result['valid']


def test_expired_regression_obligation_is_fail(tmp_path):
    now = datetime.now(timezone.utc)
    put(tmp_path, 'regression-obligation.json', {'owner': 'incident-owner', 'task_ref': 'regression-task', 'status': 'TRACKED', 'created_at': (now-timedelta(hours=25)).isoformat(), 'due_at': (now-timedelta(hours=1)).isoformat()})
    checks, errors = {}, []
    gate._route_specific_checks('hotfix', tmp_path, 'candidate', checks, errors)
    assert checks['regression_obligation'] == 'FAIL'
