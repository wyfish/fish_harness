"""Offline bundle integrity fixtures; no agent identities are authenticated."""
import hashlib
import importlib.util
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('live_validation', PACK / 'autonomous-multi-agent/tests/run_validation.py')
assert spec and spec.loader
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def artifact(bundle, name, content):
    path = bundle / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return {'ref': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def fixture(tmp_path):
    import sys
    sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
    from gate_enforcer import compute_candidate_fingerprint
    from route_contracts import dependency_context, FINGERPRINT_VERSION
    root = tmp_path / 'candidate'; root.mkdir()
    (root / 'source.py').write_text('candidate = True\n')
    state = tmp_path / 'state'; state.mkdir()
    bundle = state / 'live-bundle'; bundle.mkdir()
    now = datetime.now(timezone.utc).isoformat()
    children = []
    for i in range(2):
        sid = f'offline-fixture-session-{i}'
        source = artifact(bundle, f'child-{i}/source.py', 'print("fixture output")\n')
        output = artifact(bundle, f'child-{i}/output.raw', 'fixture output\n')
        execution = dict(command=['python3.11', f'/fixture/child-{i}/source.py'], cwd=str(root),
                         exit_code=0, started_at=now, completed_at=now,
                         command_source=source, command_source_path=f'/fixture/child-{i}/source.py', output=output)
        replay = artifact(bundle, f'child-{i}/replay.json', json.dumps(execution))
        run = artifact(bundle, f'child-{i}/execution.json', json.dumps(execution))
        completion = artifact(bundle, f'child-{i}/completion.json', json.dumps(dict(session_id=sid, task_id=f'T{i}', changed_files=[source['ref']], status='COMPLETED')))
        transcript = artifact(bundle, f'child-{i}/transcript.jsonl', json.dumps({'session_id': sid, 'offline_fixture': True})+'\n')
        children.append(dict(session_id=sid, task_id=f'T{i}', provider='UNKNOWN', changed_files=[source['ref']],
                             changed_artifacts=[source], transcript=transcript, completion=completion, execution=run, parent_replay=replay))
    dispatch = artifact(bundle, 'dispatch.json', json.dumps(dict(tool='delegate_task', batch_id='offline-fixture-batch', child_session_ids=[c['session_id'] for c in children])))
    record: dict = dict(schema_version=2, verdict='PASS', recorded_at=now, candidate_root=str(root), state_dir=str(state),
                  candidate_fingerprint=compute_candidate_fingerprint(root, state), fingerprint_version=FINGERPRINT_VERSION,
                  dependency_context=dependency_context(runner_paths=['autonomous-multi-agent/tests/run_validation.py']), dispatch=dispatch, children=children)
    (bundle / 'live-e2e.json').write_text(json.dumps(record))
    return root, state, bundle, record


def test_explicit_external_bundle_integrity(tmp_path):
    root, state, bundle, _ = fixture(tmp_path)
    result = live.validate_live_bundle(state, bundle, root)
    assert result['valid'], result
    assert result['provider_status'] == 'UNKNOWN'
    assert result['scope'] == 'LOCAL_ARTIFACT_INTEGRITY_NOT_PLATFORM_ATTESTATION'


@pytest.mark.parametrize('mutation', ['missing', 'hash', 'future', 'expired', 'candidate', 'dependencies', 'overlap', 'replay', 'traversal', 'legacy'])
def test_live_bundle_rejects_invalid_or_stale_inputs(tmp_path, mutation):
    root, state, bundle, record = fixture(tmp_path)
    if mutation == 'missing':
        (bundle / record['children'][0]['transcript']['ref']).unlink()
    elif mutation == 'hash':
        (bundle / record['children'][0]['transcript']['ref']).write_text('changed bytes')
    elif mutation in {'future', 'expired'}:
        delta = timedelta(days=1 if mutation == 'future' else -31)
        record['recorded_at'] = (datetime.now(timezone.utc) + delta).isoformat()
    elif mutation == 'candidate':
        (root / 'source.py').write_text('changed = True\n')
    elif mutation == 'dependencies':
        record['dependency_context']['digest'] = 'changed'
    elif mutation == 'overlap':
        record['children'][1]['changed_files'] = record['children'][0]['changed_files']
    elif mutation == 'replay':
        record['children'][0]['parent_replay']['sha256'] = 'bad'
    elif mutation == 'traversal':
        record['children'][0]['transcript']['ref'] = '../escape'
    else:
        del record['fingerprint_version']
    (bundle / 'live-e2e.json').write_text(json.dumps(record))
    assert not live.validate_live_bundle(state, bundle, root)['valid']


def test_root_runner_passes_explicit_external_state():
    script = (PACK / 'scripts/run-pack-audit.sh').read_text()
    assert 'PACK_EVIDENCE_STATE' in script
    assert '--state-dir "$EVIDENCE_STATE"' in script
    assert '--evidence-dir "$EVIDENCE_STATE/live-bundle"' in script
