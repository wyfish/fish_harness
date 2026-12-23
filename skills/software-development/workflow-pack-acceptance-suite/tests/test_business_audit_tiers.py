"""Actual shell dispatch and structural/lint boundaries; offline, not Live signoff."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
INTERNAL = "workflow-pack-acceptance-suite/scripts/internal-integrity-audit.py"
HARDENING = "workflow-pack-acceptance-suite/scripts/commercial-hardening-audit.py"
MATRIX = "workflow-shared-references/scripts/check_capability_matrix.py"
INVENTORY = "scripts/check-inventory-counts.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def dispatch(tmp_path):
    root = tmp_path / "candidate"
    (root / "scripts").mkdir(parents=True)
    shutil.copyfile(PACK / "scripts/run-pack-audit.sh", root / "scripts/run-pack-audit.sh")
    shutil.copytree(PACK / 'workflow-shared-references/scripts', root / 'workflow-shared-references/scripts', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(PACK / 'workflow-shared-references/references', root / 'workflow-shared-references/references')
    (root / "scripts/cleanup-artifacts.sh").write_text("#!/bin/bash\nexit 0\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.jsonl"
    shim = bin_dir / "python3.11"
    # Only expensive pack controls are stubbed. Release validation executes the
    # unchanged production validator against the explicit fixture candidate.
    shim.write_text(f"#!{sys.executable}\n" + """import json, os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
if args and args[0] == '-B':
    args = args[1:]
if args and args[0] in ('-c', '--version'):
    raise SystemExit(subprocess.call([sys.executable, *args]))
with open(os.environ['AUDIT_CALLS'], 'a') as out:
    out.write(json.dumps({'args': args, 'tmpdir': os.environ.get('TMPDIR'),
                          'bytecode': os.environ.get('PYTHONDONTWRITEBYTECODE')}) + '\\n')
if '--live-e2e' in args:
    raise SystemExit(subprocess.call([sys.executable, os.environ['REAL_LIVE_VALIDATOR'], *args[1:]]))
if args and args[0] == '-':
    source = sys.stdin.read()
    if 'all 67 skills' in source:
        print('duplicate version/inventory scan')
        raise SystemExit(0)
    raise SystemExit(subprocess.run([sys.executable, *args], input=source, text=True).returncode)
if os.environ.get('FAIL_CONTROL') and any(os.environ['FAIL_CONTROL'] in a for a in args):
    raise SystemExit(1)
if os.environ.get('MUTATE_CONTROL') and any(os.environ['MUTATE_CONTROL'] in a for a in args):
    (Path.cwd() / 'drift.py').write_text('drift = True\\n')
print('offline dispatch stub; no business or Live result')
""")
    shim.chmod(0o755)
    # Keep ordinary shell utilities, but hide other Python choices.
    for name in ("bash", "dirname", "mktemp", "rm", "git"):
        binary = shutil.which(name)
        assert binary is not None
        os.symlink(binary, bin_dir / name)
    state = tmp_path / "state"
    state.mkdir()
    env = dict(os.environ, PATH=str(bin_dir), AUDIT_CALLS=str(log),
               TMPDIR=str(tmp_path), PACK_EVIDENCE_STATE=str(state),
               REAL_LIVE_VALIDATOR=str(PACK / "autonomous-multi-agent/tests/run_validation.py"))
    return root, state, log, env


def test_audit_receipt_reuse_rejects_missing_failure_drift_and_partial_index(dispatch):
    root, state, log, env = dispatch
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    result, calls = invoke(dispatch, '--check')
    assert result.returncode != 0 and not any(c['args'][:2] == ['-m', 'pytest'] for c in calls)
    result, _ = invoke(dispatch, '--tier', 'routine')
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = root / '.hermes/state/pack-audit.json'
    assert json.loads(receipt.read_text())['status'] == 'PASS'
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    result, calls = invoke(dispatch, '--check')
    assert result.returncode == 0, result.stdout + result.stderr
    assert not any(c['args'][:2] == ['-m', 'pytest'] for c in calls)
    (root / 'new.py').write_text('VALUE = 1\n')
    assert invoke(dispatch, '--check')[0].returncode != 0
    assert invoke(dispatch, '--tier', 'routine')[0].returncode == 0
    assert invoke(dispatch, '--check')[0].returncode != 0  # audited but not staged
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    assert invoke(dispatch, '--check')[0].returncode == 0
    assert invoke(dispatch, '--tier', 'routine', fail_control='check-inventory-counts.py')[0].returncode == 1
    assert json.loads(receipt.read_text())['status'] != 'PASS'
    assert invoke(dispatch, '--check')[0].returncode != 0


@pytest.mark.parametrize('mutation', ['running', 'malformed', 'root', 'environment', 'release', 'during-run'])
def test_reuse_does_not_accept_interrupted_invalid_or_changed_audit(dispatch, mutation):
    root, state, log, env = dispatch
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    assert invoke(dispatch, '--tier', 'routine')[0].returncode == 0
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    path = root / '.hermes/state/pack-audit.json'
    record = json.loads(path.read_text())
    if mutation == 'running': record['status'] = 'RUNNING'
    elif mutation == 'root': record['candidate_root'] = str(root.parent)
    elif mutation == 'environment': record['environment'] = {}
    elif mutation == 'during-run':
        result = subprocess.run(['/bin/bash', str(root / 'scripts/run-pack-audit.sh')], cwd=root,
                                env=dict(env, MUTATE_CONTROL='check-inventory-counts.py'), capture_output=True, text=True)
        assert result.returncode == 1
        assert json.loads(path.read_text())['status'] == 'FAILED'
    if mutation not in ('release', 'during-run'):
        path.write_text('{bad' if mutation == 'malformed' else json.dumps(record))
    result, calls = invoke(dispatch, '--check', *(['--tier', 'release'] if mutation == 'release' else []))
    assert result.returncode != 0
    assert not any(c['args'][:2] == ['-m', 'pytest'] for c in calls)


def test_commit_reuse_ignores_root_operational_hermes_but_rejects_source(dispatch):
    root, _, _, _ = dispatch
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    (root / '.gitignore').write_text('.hermes/\nignored-source.py\n')
    state = root / '.hermes'; state.mkdir()
    (state / 'commit-msg-pack-slim.txt').write_text('operational commit message\n')
    assert invoke(dispatch)[0].returncode == 0
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    result, calls = invoke(dispatch, '--check')
    assert result.returncode == 0, result.stdout + result.stderr
    assert not any(c['args'][:2] == ['-m', 'pytest'] for c in calls)
    (root / 'ignored-source.py').write_text('SOURCE = True\n')
    assert invoke(dispatch, '--check')[0].returncode != 0


def test_reuse_rejects_staged_executable_bit_change(dispatch):
    root, _, _, _ = dispatch
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    script = root / 'scripts/run-pack-audit.sh'
    script.chmod(0o755)
    assert invoke(dispatch)[0].returncode == 0
    subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
    assert invoke(dispatch, '--check')[0].returncode == 0
    subprocess.run(['git', '-C', str(root), 'update-index', '--chmod=-x', 'scripts/run-pack-audit.sh'], check=True)
    assert invoke(dispatch, '--check')[0].returncode != 0


def test_audit_record_transactions_hold_shared_lock(dispatch):
    """Execute real embedded record code; do not run any audit control."""
    import fcntl
    root, _, _, env = dispatch
    source = (root / 'scripts/run-pack-audit.sh').read_text().split("<<'PY'\n", 1)[1].split('\nPY\n', 1)[0]
    state = root / '.hermes/state'; state.mkdir(parents=True)
    with (state / 'pack-audit.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        process = subprocess.Popen([sys.executable, '-B', '-c', source, str(root), 'start', 'routine', '', '0'],
                                   cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            with pytest.raises(subprocess.TimeoutExpired): process.communicate(timeout=0.3)
            assert not (state / 'pack-audit.json').exists()
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
            stdout, stderr = process.communicate(timeout=10)
        assert process.returncode == 0, stderr
    record = json.loads((state / 'pack-audit.json').read_text())
    result = subprocess.run([sys.executable, '-B', '-c', source, str(root), 'finish', 'routine', 'older-run', '0'],
                            env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert json.loads((state / 'pack-audit.json').read_text()) == record


def invoke(dispatch, *args, fail_control=None):
    root, state, log, env = dispatch
    if log.exists():
        log.unlink()
    env = dict(env)
    if fail_control:
        env['FAIL_CONTROL'] = fail_control
    result = subprocess.run(["/bin/bash", str(root / "scripts/run-pack-audit.sh"), *args],
                            cwd=root, env=env, capture_output=True, text=True)
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return result, calls


@pytest.mark.parametrize('args', [(), ('--tier', 'routine')])
def test_routine_has_no_live_requirement_and_single_inventory_owner(dispatch, args):
    result, calls = invoke(dispatch, *args)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not any('--live-e2e' in c['args'] for c in calls)
    assert sum(any(a.endswith('/check-inventory-counts.py') for a in c['args']) for c in calls) == 1
    assert 'duplicate version/inventory scan' not in result.stdout
    for control in (HARDENING, INTERNAL, 'check_references.py', 'check_templates.py', MATRIX,
                    'adversarial_control_plane_probe.py', 'comprehensive_suite.py'):
        assert any(any(control in a for a in c['args']) for c in calls), control
    assert any(c['args'][:3] == ['-m', 'pytest', '-q'] for c in calls)
    assert all(Path(c['tmpdir']).is_relative_to(Path(dispatch[3]['TMPDIR'])) for c in calls)
    assert all(c['bytecode'] == '1' for c in calls)
    assert 'business/commercial readiness: NOT ASSESSED' in result.stdout


def test_routine_aggregates_real_control_failure_without_live_fanout(dispatch):
    result, calls = invoke(dispatch, '--tier', 'routine', fail_control='check-inventory-counts.py')
    assert result.returncode == 1
    assert any('comprehensive_suite.py' in a for c in calls for a in c['args'])
    assert not any('--live-e2e' in c['args'] for c in calls)


@pytest.mark.parametrize('args', [('--tier',), ('--tier', 'periodic'), ('--bogus',)])
def test_invalid_tier_is_rejected_before_controls(dispatch, args):
    result, calls = invoke(dispatch, *args)
    assert result.returncode == 2
    assert calls == []


def offline_bundle(root, state):
    """Durable offline artifact fixture only; provider/identity remain UNKNOWN."""
    sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
    from gate_enforcer import compute_candidate_fingerprint
    from route_contracts import dependency_context, FINGERPRINT_VERSION
    bundle = state / 'live-bundle'
    bundle.mkdir()
    def artifact(name, text):
        path = bundle / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return {'ref': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    now = datetime.now(timezone.utc).isoformat()
    children = []
    for i in range(2):
        sid = f'offline-audit-fixture-{i}'
        source = artifact(f'child-{i}/source.py', 'print("offline fixture")\n')
        output = artifact(f'child-{i}/output.raw', 'offline fixture\n')
        run = dict(command=[sys.executable, f'/fixture/child-{i}/source.py'], cwd=str(root),
                   exit_code=0, started_at=now, completed_at=now,
                   command_source=source, command_source_path=f'/fixture/child-{i}/source.py', output=output)
        children.append(dict(session_id=sid, task_id=f'T{i}', provider='UNKNOWN', changed_files=[source['ref']],
            changed_artifacts=[source], transcript=artifact(f'child-{i}/transcript.jsonl', json.dumps({'session_id': sid, 'offline_fixture': True})+'\n'),
            completion=artifact(f'child-{i}/completion.json', json.dumps(dict(session_id=sid, task_id=f'T{i}', changed_files=[source['ref']], status='COMPLETED'))),
            execution=artifact(f'child-{i}/execution.json', json.dumps(run)), parent_replay=artifact(f'child-{i}/replay.json', json.dumps(run))))
    dispatch_ref = artifact('dispatch.json', json.dumps(dict(tool='delegate_task', batch_id='offline-audit-batch', child_session_ids=[c['session_id'] for c in children])))
    record = dict(schema_version=2, verdict='PASS', recorded_at=now, candidate_root=str(root), state_dir=str(state),
                  candidate_fingerprint=compute_candidate_fingerprint(root, state), fingerprint_version=FINGERPRINT_VERSION,
                  dependency_context=dependency_context(runner_paths=['autonomous-multi-agent/tests/run_validation.py']), dispatch=dispatch_ref, children=children)
    (bundle / 'live-e2e.json').write_text(json.dumps(record))
    return bundle, record


@pytest.mark.parametrize('mutation', ['missing', 'expired', 'candidate', 'wrong-root', 'valid'])
def test_release_dispatches_real_candidate_bound_live_validator(dispatch, mutation):
    root, state, _, _ = dispatch
    if mutation != 'missing':
        bundle, record = offline_bundle(root, state)
        if mutation == 'expired':
            record['recorded_at'] = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        elif mutation == 'candidate':
            (root / 'changed.py').write_text('changed = True\n')
        elif mutation == 'wrong-root':
            record['candidate_root'] = str(root.parent)
        (bundle / 'live-e2e.json').write_text(json.dumps(record))
    result, calls = invoke(dispatch, '--tier', 'release')
    live_calls = [c for c in calls if '--live-e2e' in c['args']]
    assert len(live_calls) == 1
    argv = live_calls[0]['args']
    assert argv[argv.index('--candidate-root')+1] == str(root)
    assert argv[argv.index('--state-dir')+1] == str(state)
    assert result.returncode == (0 if mutation == 'valid' else 1), result.stdout + result.stderr
    assert 'not platform identity attestation' in result.stdout if mutation == 'valid' else 'FAIL' in result.stdout


@pytest.fixture
def source_pack(tmp_path):
    root = tmp_path / 'pack'
    shutil.copytree(PACK, root, ignore=shutil.ignore_patterns('.git', '.hermes', '__pycache__', '.pytest_cache'))
    return root


def checker(root, relative):
    args = [sys.executable, '-B', str(root / relative)]
    if relative == INTERNAL:
        args += ['--ci', '--pack-dir', str(root)]
    elif relative == HARDENING:
        args += [str(root)]
    return subprocess.run(args, cwd=root, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), capture_output=True, text=True)


@pytest.mark.parametrize('script', [INTERNAL, HARDENING, MATRIX])
def test_other_checkers_do_not_own_version_drift(source_pack, script):
    for index, relative in enumerate(('node-backend/SKILL.md', 'python-ecosystem/SKILL.md', 'java-ecosystem/SKILL.md')):
        path = source_pack / relative
        text = path.read_text()
        import re
        path.write_text(re.sub(r'^version:.*$', f'version: 99.1.{index}', text, flags=re.M))
    path = source_pack / 'workflow-shared-references/capability-matrix.json'
    data = json.loads(path.read_text()); data['pack_version'] = '99.1.2'; path.write_text(json.dumps(data))
    result = checker(source_pack, script)
    assert result.returncode == 0, result.stdout + result.stderr
    assert checker(source_pack, INVENTORY).returncode == 1


@pytest.mark.parametrize('mutation', ['wording', 'bad-yaml', 'missing-file', 'dangling-ref'])
def test_internal_wording_lint_does_not_mask_structural_errors(source_pack, mutation):
    path = source_pack / 'dual-review/SKILL.md'
    if mutation == 'wording':
        path.write_text(path.read_text().replace('(d)', 'fourth evidence').replace('independent review', 'external review'))
    elif mutation == 'bad-yaml':
        path.write_text('---\nname: [broken\n---\n')
    elif mutation == 'missing-file':
        path.unlink()
    else:
        path.write_text(path.read_text().replace('related_skills: [', 'related_skills: [missing-business-skill, '))
    result = checker(source_pack, INTERNAL)
    assert result.returncode == (0 if mutation == 'wording' else 1), result.stdout + result.stderr
    if mutation == 'wording':
        assert 'DOCUMENTATION LINT' in result.stdout and 'NOT RUN' in result.stdout


@pytest.mark.parametrize('mutation', ['wording', 'bad-yaml', 'dangling-support'])
def test_hardening_wording_advisory_and_real_structure_blocking(source_pack, mutation):
    path = source_pack / 'node-backend/SKILL.md'
    if mutation == 'wording':
        path.write_text(path.read_text().replace('## Role', '## Purpose'))
    elif mutation == 'bad-yaml':
        path.write_text('---\nname: [broken\n---\n')
    else:
        path.write_text(path.read_text() + '\n`references/missing-business-file.md`\n')
    result = checker(source_pack, HARDENING)
    assert result.returncode == (0 if mutation == 'wording' else 1), result.stdout + result.stderr
    if mutation == 'wording':
        assert 'DOCUMENTATION LINT' in result.stdout


def test_guard_fixture_isolation_drives_unchanged_production_decisions(tmp_path):
    command = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
               f'--basetemp={tmp_path / "nested-guard"}', 'patches/tests/test_guard_integration.py']
    result = subprocess.run(command, cwd=PACK, env=dict(os.environ, TMPDIR=str(tmp_path),
                            PYTHONDONTWRITEBYTECODE='1'), capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'skipped' not in result.stdout and 'passed' in result.stdout

