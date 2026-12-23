"""B2/B3 regression tests: local replay is provenance, not platform attestation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import lane_event as lane
import recovery_ledger as recovery
from gate_enforcer import compute_candidate_fingerprint


class RecoveryLineageRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='recovery-lineage-', dir=str(Path.home() / '.hermes/cache/scratch'))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / '.hermes/state'
        self.state.mkdir(parents=True)
        (self.root / 'app.py').write_text('value = 1\n')
        self.fp = compute_candidate_fingerprint(self.root, self.state)
        self.command = [sys.executable, '-B', '-c', "from app import value; assert value == 1; print('recovery candidate behavior passed')"]
        run = subprocess.run(self.command, cwd=self.root, capture_output=True, text=True, timeout=5)
        self.assertEqual(0, run.returncode)
        self.evidence: dict = dict(lane_id='a', candidate_fingerprint=self.fp, command=self.command,
                             cwd=str(self.root), exit_code=0, output=run.stdout + run.stderr)
        self.ledger = self.state / 'recovery.jsonl'
        self.ledger.write_text(json.dumps(dict(schema_version=2, lane_id='a', candidate_fingerprint=self.fp,
            scenario='stale_review', state='recovered', evidence_refs=['execution.json'])) + '\n')
        self.write_evidence()

    def write_evidence(self, data=None):
        (self.state / 'execution.json').write_text(json.dumps(self.evidence if data is None else data))

    def validate(self):
        return recovery.validate_recovery_ledger(self.ledger, self.root, self.state, 'a')

    def emit(self, event, **kwargs):
        return lane.append_event(dict(event=event, lane_id='a', route='full', phase='execution',
            provenance='test', timestamp='2026-10-09T00:00:00Z', **kwargs), self.state / 'events.jsonl')

    def test_two_blocked_old_ref_rejected_current_ref_succeeds(self):
        first = self.emit('lane.blocked')
        second = self.emit('lane.blocked')
        with self.assertRaisesRegex(ValueError, 'current blocked'):
            self.emit('lane.reconciled', blocked_ref=first['event_id'])
        result = self.emit('lane.reconciled', blocked_ref=second['event_id'])
        self.assertEqual(3, result['sequence'])
        self.assertEqual(second['event_id'], result['blocked_ref'])

    def test_legitimate_recovery_replays(self):
        self.assertEqual('recovered', self.validate()[0]['state'])

    def test_exit37_self_report_rejected(self):
        self.write_evidence(dict(self.evidence, command=[sys.executable, '-B', '-c', 'raise SystemExit(37)']))
        with self.assertRaisesRegex(ValueError, 'replay'):
            self.validate()

    def test_wrong_lane_rejected_before_execution(self):
        self.write_evidence(dict(self.evidence, lane_id='b'))
        self.reject_without_execution()

    def test_missing_lane_rejected_before_execution(self):
        data = dict(self.evidence); del data['lane_id']; self.write_evidence(data)
        self.reject_without_execution()

    def test_wrong_cwd_rejected_before_execution(self):
        other = self.root / 'other'; other.mkdir()
        self.write_evidence(dict(self.evidence, cwd=str(other)))
        self.reject_without_execution()

    def test_wrong_declared_root_rejected_before_execution(self):
        self.write_evidence(dict(self.evidence, candidate_root=str(self.root.parent)))
        self.reject_without_execution()

    def test_missing_cwd_rejected_before_execution(self):
        data = dict(self.evidence); del data['cwd']; self.write_evidence(data)
        self.reject_without_execution()

    def reject_without_execution(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('must not execute')) as spawn:
            with self.assertRaises(ValueError): self.validate()
            spawn.assert_not_called()

    def test_missing_or_malformed_commands_not_executed(self):
        for command in (None, [], 'python -c pass', [''], [sys.executable, 7], [sys.executable, '\x00']):
            with self.subTest(command=command):
                self.write_evidence(dict(self.evidence, command=command))
                self.reject_without_execution()

    def test_missing_output_not_executed(self):
        data = dict(self.evidence); del data['output']; self.write_evidence(data)
        self.reject_without_execution()

    def test_output_tampering_rejected(self):
        self.write_evidence(dict(self.evidence, output='fabricated recovery candidate behavior passed\n'))
        with self.assertRaisesRegex(ValueError, 'output'): self.validate()

    def test_output_ref_hash_positive_and_tamper_negative(self):
        output = self.evidence['output'].encode()
        target = self.state / 'captured.txt'; target.write_bytes(output)
        data = dict(self.evidence, output_ref='captured.txt', output_sha256=hashlib.sha256(output).hexdigest())
        del data['output']; self.write_evidence(data)
        self.assertEqual(1, len(self.validate()))
        target.write_text('tampered recovery candidate behavior passed\n')
        self.reject_without_execution()

    def test_output_ref_traversal_rejected(self):
        self.write_evidence(dict(self.evidence, output_ref='../captured.txt', output_sha256='a' * 64))
        self.reject_without_execution()

    def test_exit_bool_not_success(self):
        self.write_evidence(dict(self.evidence, exit_code=False))
        self.reject_without_execution()

    def test_bad_timeout_rejected_before_execution(self):
        for timeout in (0, -1, 61, True, '1', float('nan'), float('inf')):
            with self.subTest(timeout=timeout):
                self.write_evidence(dict(self.evidence, timeout_seconds=timeout))
                self.reject_without_execution()

    def test_timeout_is_bounded(self):
        self.write_evidence(dict(self.evidence, command=[sys.executable, '-B', '-c', 'import time; time.sleep(10)'], timeout_seconds=0.1))
        with self.assertRaisesRegex(ValueError, 'timeout'): self.validate()

    def test_normalization_is_explicit_and_preserves_counts(self):
        command = [sys.executable, '-B', '-c', "print('Ran 3 tests in 0.23s')"]
        self.write_evidence(dict(self.evidence, command=command, output='Ran 3 tests in 0.17s\n'))
        with self.assertRaises(ValueError): self.validate()
        self.write_evidence(dict(self.evidence, command=command, output='Ran 3 tests in 0.17s\n', output_normalization='runner-elapsed-v1'))
        self.assertEqual(1, len(self.validate()))
        self.write_evidence(dict(self.evidence, command=command, output='Ran 4 tests in 0.17s\n', output_normalization='runner-elapsed-v1'))
        with self.assertRaises(ValueError): self.validate()

    def test_unknown_normalization_not_executed(self):
        self.write_evidence(dict(self.evidence, output_normalization='strip-anything'))
        self.reject_without_execution()

    def test_wrong_candidate_rejected_before_execution(self):
        self.write_evidence(dict(self.evidence, candidate_fingerprint='stale'))
        self.reject_without_execution()

    def test_wrong_declared_state_rejected_before_execution(self):
        self.write_evidence(dict(self.evidence, state_dir=str(self.root)))
        self.reject_without_execution()

    def test_real_stderr_is_compared(self):
        command = [sys.executable, '-B', '-c', "import sys; print('recovery candidate stdout'); print('recovery candidate stderr', file=sys.stderr)"]
        captured = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=5)
        self.write_evidence(dict(self.evidence, command=command, output=captured.stdout + captured.stderr))
        self.assertEqual(1, len(self.validate()))

    def test_output_limit_is_bounded(self):
        command = [sys.executable, '-B', '-c', "print('x' * (5 * 1024 * 1024))"]
        self.write_evidence(dict(self.evidence, command=command))
        with self.assertRaisesRegex(ValueError, 'output limit'): self.validate()

    def test_child_inheriting_output_does_not_hang(self):
        command = [sys.executable, '-B', '-c', "import subprocess,sys; subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(10)']); print('recovery candidate behavior passed')"]
        self.write_evidence(dict(self.evidence, command=command, timeout_seconds=0.5))
        self.assertEqual(1, len(self.validate()))

    def test_output_ref_symlink_escape_not_executed(self):
        outside = self.root / 'outside.txt'; outside.write_text(self.evidence['output'])
        (self.state / 'escape.txt').symlink_to(outside)
        self.write_evidence(dict(self.evidence, output_ref='escape.txt', output_sha256=hashlib.sha256(outside.read_bytes()).hexdigest()))
        self.reject_without_execution()

    def test_all_references_preflight_before_any_execution(self):
        row = json.loads(self.ledger.read_text()); row['evidence_refs'].append('bad.json')
        self.ledger.write_text(json.dumps(row) + '\n')
        (self.state / 'bad.json').write_text(json.dumps(dict(self.evidence, command=[])))
        self.reject_without_execution()

    def test_candidate_mutation_during_replay_rejected(self):
        self.write_evidence(dict(self.evidence, command=[sys.executable, '-B', '-c', "from pathlib import Path; Path('app.py').write_text('value = 2\\n'); print('recovery candidate behavior passed')"]))
        with self.assertRaisesRegex(ValueError, 'candidate'): self.validate()


if __name__ == '__main__':
    unittest.main()
