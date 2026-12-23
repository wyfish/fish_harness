"""V1 real short-chain subprocess regression; not hours of runtime stability.

Every archive is made by the pack CLI; restore uses its public API in a fresh
process (there is no restore CLI). TTL backdating is explicitly simulated using
an isolated test-only key. Resume gating executes the portable public CLI with
valid shared fixtures; this is not live reviewer/provider or multi-hour evidence.
No provider calls, native runtime changes, or global key reads are performed.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

PACK = Path(__file__).resolve().parents[2]
PORTABLE = Path('/Users/yuwang/ai_tools/portable-dev-pack')
COMPACTOR = PACK / 'autonomous-multi-agent/scripts/context_compactor.py'
GUARD = PACK / 'scripts/tool-guard.py'
PROBES = Path('/Users/yuwang/.hermes/cache/scratch/dev-pack-repair-20261013/long-chain-final')
RESTORE = """import importlib.util,json,os,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('cc',sys.argv[1]); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
messages=m.restore_context(json.loads(Path(sys.argv[2]).read_text()))
Path(sys.argv[3]).write_text(json.dumps(messages,ensure_ascii=False,sort_keys=True,separators=(',',':')))
print(json.dumps({'pid':os.getpid(),'restored_messages':len(messages)}))
"""
GUARD_PROBE = """import importlib.util,json,os,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
spec=importlib.util.spec_from_file_location('guard',sys.argv[1]); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
root=Path(sys.argv[2]); state=root/'.hermes/state'; path=state/'lane_event.json'; mode=sys.argv[3]
if mode=='expire':
    d=json.loads(path.read_text()); d['recorded_at']=(datetime.now(timezone.utc)-timedelta(hours=7)).isoformat(); path.write_text(json.dumps(m._sign_lane_event(d)))
elif mode=='identity':
    d=json.loads(path.read_text()); d['session_id']='tampered-identity'; path.write_text(json.dumps(d))
elif mode=='content':
    before=path.stat(); d=json.loads(path.read_text()); d['task']='tampered-content'; path.write_text(json.dumps(d)); os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
blocked=m.validate_lane_event(state,root)
print(json.dumps({'pid':os.getpid(),'mode':mode,'blocked':blocked}))
"""


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


class Probe:
    def __init__(self, name):
        self.root = PROBES / (name + '-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)
        self.env = dict(os.environ, HERMES_HOME=str(self.root / 'isolated-home'), PYTHONDONTWRITEBYTECODE='1')
        self.env.pop('HERMES_WORKFLOW_GUARD_SECRET', None)
        self.env.pop('TOOL_GUARD_MAX_AGE_HOURS', None)
        self.refs = []
        self.start = time.monotonic()
        self.write('restore.py', RESTORE)
        self.write('guard_probe.py', GUARD_PROBE)

    def write(self, name, value):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value if isinstance(value, str) else canonical_bytes(value).decode())
        return p

    def run(self, *args, expected=0, cwd=None):
        command = [sys.executable, *map(str, args)]
        start = time.monotonic()
        process = subprocess.Popen(command, cwd=cwd or self.root, env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            stdout, stderr = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
            raise AssertionError('30-second process limit exceeded: ' + repr(command))
        index = len(self.refs) + 1
        out = self.write(f'execution/{index:03}.stdout.txt', stdout)
        err = self.write(f'execution/{index:03}.stderr.txt', stderr)
        self.refs.append({'step': index, 'command': command, 'cwd': str(cwd or self.root), 'pid': process.pid,
                          'returncode': process.returncode, 'walltime_seconds': time.monotonic() - start,
                          'stdout_ref': str(out), 'stderr_ref': str(err),
                          'stdout_sha256': hashlib.sha256(stdout.encode()).hexdigest()})
        self.finish('IN_PROGRESS')
        assert process.returncode == expected, (command, stdout, stderr)
        return stdout

    def finish(self, status, **extra):
        self.write('execution-manifest.json', {
            'status': status, 'flow_steps': len(self.refs), 'walltime_seconds': time.monotonic() - self.start,
            'executions': self.refs, 'compactor_sha256': hashlib.sha256(COMPACTOR.read_bytes()).hexdigest(),
            'limits': ['short local subprocess chain, not multi-hour stability', 'TTL timestamp backdating is simulation',
                       'requested symbolic model fields are not actual provider switching',
                       'no live agent fanout in this regression', 'review roles are fixtures, not independent live reviewers'],
            'actual_provider_switch': 'UNKNOWN', 'multi_hour_stability': 'UNKNOWN', **extra})
        if status != 'IN_PROGRESS':
            print('V1 execution manifest:', self.root / 'execution-manifest.json')


def test_cli_multi_round_lossless_restart_fail_and_symbolic_model():
    p = Probe('archive')
    golden = [
        {'role': 'user', 'content': '授权=APPROVED\nFAIL stays FAIL; 下一步=independent-review\t原文'},
        {'role': 'assistant', 'content': [{'type': 'text', 'text': 'opaque 零损失'}],
         'tool_calls': [{'id': 'call-exact-001', 'function': {'arguments': '{"literal":"\\n"}'}}]},
        {'role': 'tool', 'content': 'actual fixture history, not provider output', 'tool_call_id': 'call-exact-001'},
    ]
    p.write('golden-original.json', golden)
    source = p.write('input-0.json', golden)
    state_history = []
    archive = p.root / 'not-yet-created.json'
    output = p.root / 'not-yet-output.json'
    compacted = []
    for round_no in range(6):
        state = {'authority': 'user-authorized-test-scope', 'approval_revision': 'V1',
                 'candidate': f'tree-{round_no}', 'review': 'FAIL', 'blockers': ['independent-review'],
                 'next': 'independent-review', 'requested_model': 'symbolic-A' if round_no < 3 else 'symbolic-B',
                 'requested_provider': 'not-called', 'actual_provider_switch': False}
        statefile = p.write(f'canonical/{round_no}.json', state)
        output = p.root / f'compacted-{round_no}.json'
        archive = p.root / f'archive-{round_no}.json'
        p.run(COMPACTOR, 'compact', '--history-file', source, '--keep-last', round_no % 2,
              '--canonical-state-file', statefile, '--archive-file', archive, '--output', output)
        compacted = json.loads(output.read_text())
        assert compacted[0]['compacted'] is True
        assert compacted[0]['archive_sha256'] == hashlib.sha256(archive.read_bytes()).hexdigest()
        payload = json.loads(archive.read_text())
        assert payload['canonical_state'] == state
        assert payload['state_history'] == state_history
        assert payload['messages'] == golden
        assert compacted[0]['canonical_state']['review'] == 'FAIL'  # no inherited PASS
        restored = p.root / f'restored-{round_no}.json'
        p.run(p.root / 'restore.py', COMPACTOR, output, restored)
        assert restored.read_bytes() == canonical_bytes(golden)  # exact values/opaque fields
        assert archive.stat().st_mode & 0o777 == 0o600
        if round_no:
            (p.root / f'archive-{round_no - 1}.json').unlink()
            p.run(p.root / 'restore.py', COMPACTOR, output, restored)
            assert restored.read_bytes() == canonical_bytes(golden)
        state_history.append(state)
        addition = {'role': 'user', 'content': f'round={round_no}; changed candidate; FAIL not cleared\n逐字'}
        golden.append(addition)
        source = p.write(f'input-{round_no + 1}.json', compacted + [addition])
    before = archive.stat()
    archive.write_bytes(archive.read_bytes().replace(b'FAIL', b'PASS', 1))
    os.utime(archive, ns=(before.st_atime_ns, before.st_mtime_ns))
    p.run(p.root / 'restore.py', COMPACTOR, output, p.root / 'tampered-restored.json', expected=1)
    assert not (p.root / 'tampered-restored.json').exists()
    p.run(COMPACTOR, 'compact', '--history-file', output, '--keep-last', '0',
          '--archive-file', p.root / 'blocked-archive.json', '--output', p.root / 'blocked-output.json')
    assert json.loads((p.root / 'blocked-output.json').read_text()) == compacted
    assert not (p.root / 'blocked-archive.json').exists()
    p.finish('PASS', rounds=6, history_comparison='canonical UTF-8 bytes, all content values unchanged',
             corruption_block='same-mtime archive content rejected; subsequent compact lossless fallback')


def test_signed_guard_fresh_simulated_expired_identity_content_and_reissue():
    p = Probe('ttl')
    root = p.root / 'project'
    (root / '.hermes/state').mkdir(parents=True)
    task = 'V1 isolated signed TTL regression'

    def issue():
        stdout = p.run(GUARD, 'engage', '--route', 'full', '--task', task, '--cwd', root)
        nonce = stdout.strip().split('ROUTER_NONCE=', 1)[1]
        # No --session-id: the session id is stamped by the runtime after this
        # call, never chosen by the caller (cross-session replay defence).
        p.run(GUARD, 'record', '--route', 'full', '--task', task, '--cwd', root,
              '--router-nonce', nonce)

    def validate(mode):
        return json.loads(p.run(p.root / 'guard_probe.py', GUARD, root, mode))['blocked']

    issue()
    assert validate('fresh') is None
    assert validate('expire')['blocked_by'] == 'lane_event_stale'
    assert validate('fresh')['blocked_by'] == 'lane_event_stale'  # fresh process cannot refresh TTL
    issue()
    assert validate('fresh') is None
    assert validate('identity')['blocked_by'] == 'lane_event_unsigned'
    issue()
    assert validate('content')['blocked_by'] == 'lane_event_unsigned'
    issue()
    assert validate('fresh') is None
    p.finish('PASS', ttl='seven-hour backdated valid signature; no seven-hour wait',
             restart='each guard issue/validation is a terminated child plus new process',
             key_scope=str(p.root / 'isolated-home/state/workflow_guard.key'))


def test_resume_fail_candidate_change_reverify_restart_pending():
    """Real local gate CLI continuation; fixture roles are not live reviewers."""
    p = Probe('resume')
    root = p.root / 'project'
    root.mkdir()
    fixture = p.write('fixture.py', """import json,os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from test_review_evidence_repair import review_state
state=review_state(Path(sys.argv[2]),'full')
print(json.dumps({'pid':os.getpid(),'state':str(state),
                  'candidate':json.loads((state/'verification.json').read_text())['candidate_fingerprint']}))
""")
    fixture_tests = PORTABLE / 'scripts/tests'
    p.run(fixture, fixture_tests, root)
    state = root / '.state'
    initial_candidate = json.loads((state / 'verification.json').read_text())['candidate_fingerprint']
    review_path = state / 'reviews/independent-0.json'
    passing_review = json.loads(review_path.read_text())
    failed_review = dict(passing_review, verdict='FAIL')
    p.write('project/.state/reviews/independent-0.json', failed_review)
    p.write('original-failed-review.json', failed_review)
    transitions = []

    def resume(label, next_gate=None, complete=False):
        # A new, terminated OS process for every resolution, against the same root.
        result = json.loads(p.run(PORTABLE / 'scripts/resume-helper.py', '--json', '--lane', 'full', cwd=root))
        assert result['lane'] == 'full', result
        assert result['all_complete'] is complete, result
        if next_gate:
            assert result['next_gate_id'] == next_gate, result
        transitions.append({'label': label, 'next_gate_id': result.get('next_gate_id'),
                            'all_complete': result['all_complete'], 'execution_step': len(p.refs)})
        p.write('resume-transitions.json', transitions)
        return result

    resume('failed-review', 'independent-review')
    resume('failed-review-new-process', 'independent-review')
    assert json.loads(review_path.read_text())['verdict'] == 'FAIL'
    history = p.write('fail-history.json', [{'role': 'user', 'content': 'FAIL must survive restart; repair independent-review'}])
    canonical = {'authority': 'isolated full fixture only', 'candidate': initial_candidate,
                 'review': 'FAIL', 'blockers': ['independent-review'], 'next': 'independent-review'}
    canonical_path = p.write('fail-canonical.json', canonical)
    compacted = p.root / 'fail-compacted.json'
    p.run(COMPACTOR, 'compact', '--history-file', history, '--keep-last', '0',
          '--canonical-state-file', canonical_path, '--archive-file', p.root / 'fail-archive.json', '--output', compacted)
    restored = p.root / 'fail-restored.json'
    p.run(p.root / 'restore.py', COMPACTOR, compacted, restored)
    assert restored.read_bytes() == canonical_bytes(json.loads(history.read_text()))
    assert json.loads(compacted.read_text())[0]['canonical_state'] == canonical
    resume('archived-fail-still-blocked', 'independent-review')

    # Repair only the failed role on the unchanged candidate, then actually replay Green.
    p.write('project/.state/reviews/independent-0.json', passing_review)
    resume('repaired-same-candidate', complete=True)
    old_verification = (state / 'verification.json').read_bytes()
    p.write('project/changed.py', '"""A new candidate requires new evidence, not inherited PASS."""\n')
    resume('changed-candidate', 'independent-review')
    resume('changed-candidate-new-process', 'independent-review')
    assert (state / 'verification.json').read_bytes() == old_verification

    # Reuse the valid shared fixture: this executes unittest and binds all fresh evidence.
    fresh = json.loads(p.run(fixture, fixture_tests, root))
    assert fresh['candidate'] != initial_candidate
    later = {name: json.loads((state / name).read_text()) for name in
             ('reviews/acceptance.json', 'reviews/quality.json', 'verification.json')}
    for name in later:
        (state / name).unlink()
    for i in range(2):
        review = json.loads((state / f'reviews/independent-{i}.json').read_text())
        assert review['candidate_fingerprint'] == fresh['candidate']
        assert review['verdict'] == 'PASS'
    resume('fresh-independent', 'acceptance')
    p.write('project/.state/reviews/acceptance.json', later['reviews/acceptance.json'])
    resume('fresh-acceptance', 'quality')
    p.write('project/.state/reviews/quality.json', later['reviews/quality.json'])
    resume('fresh-quality', 'verification')
    p.write('project/.state/verification.json', later['verification.json'])
    resume('fresh-verification-replayed', complete=True)
    resume('verified-candidate-new-process', complete=True)
    assert json.loads((p.root / 'original-failed-review.json').read_text())['verdict'] == 'FAIL'
    assert len({ref['pid'] for ref in p.refs}) == len(p.refs)
    p.finish('PASS', candidate_before=initial_candidate, candidate_after=fresh['candidate'],
             transitions=transitions, review_identity='isolated fixture roles, not live reviewers',
             actual_provider_switch='UNKNOWN', multi_hour_stability='UNKNOWN',
             recovery='FAIL retained; explicit role repair; candidate invalidation; fresh evidence; real Green replay')
