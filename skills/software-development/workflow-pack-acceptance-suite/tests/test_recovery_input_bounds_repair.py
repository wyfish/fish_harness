"""B2 P2: malformed keys and oversized evidence fail before command replay."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.dont_write_bytecode = True
PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
sys.path.insert(0, str(PACK / 'final-verification/scripts'))
import recovery_ledger as recovery
import green_contract_validator as green
from gate_enforcer import compute_candidate_fingerprint

LIMIT = 4 * 1024 * 1024


class RecoveryInputBoundsRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='repair-b2p2-', dir=str(Path.home() / '.hermes/cache/scratch'))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / '.hermes/state'
        self.state.mkdir(parents=True)
        (self.root / 'app.py').write_text('value = 1\n')
        self.fp = compute_candidate_fingerprint(self.root, self.state)
        self.output = 'recovery candidate behavior passed\n'
        self.command = [sys.executable, '-B', '-c', "print('recovery candidate behavior passed')"]
        self.evidence = dict(lane_id='a', candidate_fingerprint=self.fp, command=self.command,
                             cwd=str(self.root), exit_code=0, output=self.output)
        self.row: dict = dict(schema_version=2, lane_id='a', candidate_fingerprint=self.fp,
                        scenario='stale_review', state='recovered', evidence_refs=['execution.json'])
        self.ledger = self.state / 'recovery.jsonl'
        self.write()

    def write(self):
        self.ledger.write_text(json.dumps(self.row) + '\n')
        (self.state / 'execution.json').write_text(json.dumps(self.evidence))

    def validate(self):
        return recovery.validate_recovery_ledger(self.ledger, self.root, self.state)

    def reject(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('must not execute')) as spawn:
            with self.assertRaises(ValueError):
                self.validate()
            result = green.check_recovery_context(str(self.ledger), self.root, self.state)
            self.assertEqual('FAIL', result[0])
            spawn.assert_not_called()

    def test_malformed_lane_and_scenario_are_structured_fail(self):
        for key in ('lane_id', 'scenario'):
            for value in ([], ['a'], {}, {'id': 'a'}, None, 7, '', '   '):
                with self.subTest(key=key, value=value):
                    self.row[key] = value
                    self.write()
                    self.reject()
            self.row[key] = 'a' if key == 'lane_id' else 'stale_review'

    def test_oversized_inline_rejected_before_command(self):
        self.evidence['output'] = 'x' * (LIMIT + 1)
        self.write()
        self.reject()

    def test_oversized_inline_utf8_bytes_rejected(self):
        data = dict(self.evidence, output='中' * (LIMIT // 3 + 1))
        with patch.object(subprocess, 'Popen') as spawn:
            with self.assertRaises(ValueError):
                recovery._execution_evidence(data, 'a', self.fp, self.root, self.state)
            spawn.assert_not_called()

    def test_oversized_output_ref_rejected_before_command(self):
        content = b'x' * (LIMIT + 1)
        (self.state / 'captured.txt').write_bytes(content)
        self.evidence.pop('output')
        self.evidence.update(output_ref='captured.txt', output_sha256=hashlib.sha256(content).hexdigest())
        self.write()
        self.reject()

    def test_oversized_json_evidence_rejected_before_command(self):
        self.evidence['padding'] = 'x' * (LIMIT + 1)
        self.write()
        self.reject()

    def test_oversized_ledger_rejected_before_command(self):
        self.ledger.write_text(json.dumps(self.row) + '\n' + ' ' * LIMIT)
        self.reject()

    def test_all_refs_preflight_before_any_command_on_oversize(self):
        self.row['evidence_refs'].append('huge.json')
        self.write()
        (self.state / 'huge.json').write_text(json.dumps(dict(self.evidence, padding='x' * LIMIT)))
        self.reject()

    def test_legal_output_ref_really_replays(self):
        content = self.output.encode()
        (self.state / 'captured.txt').write_bytes(content)
        self.evidence.pop('output')
        self.evidence.update(output_ref='captured.txt', output_sha256=hashlib.sha256(content).hexdigest())
        self.write()
        with patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as spawn:
            self.assertEqual(1, len(self.validate()))
            self.assertEqual(1, spawn.call_count)

    def test_exact_inline_byte_threshold_accepted(self):
        result = recovery._execution_evidence(dict(self.evidence, output='x' * LIMIT),
                                             'a', self.fp, self.root, self.state)
        self.assertEqual(LIMIT, len(result[1]))

    def test_exact_file_threshold_accepted(self):
        target = self.state / 'captured.txt'
        target.write_bytes(b'x' * LIMIT)
        self.assertEqual(LIMIT, len(recovery._read_bounded(target, 'output')))

    def test_file_growth_after_fstat_rejected_by_limited_read(self):
        target = self.state / 'captured.txt'
        target.write_bytes(b'x' * LIMIT)
        real_fstat = os.fstat
        grown = False
        def grow_after_stat(fd):
            nonlocal grown
            result = real_fstat(fd)
            if not grown and result.st_size == LIMIT:
                grown = True
                with target.open('ab') as writer:
                    writer.write(b'x')
            return result
        with patch.object(recovery.os, 'fstat', side_effect=grow_after_stat):
            with self.assertRaisesRegex(ValueError, 'limit'):
                recovery._read_bounded(target, 'output')
        self.assertTrue(grown)

    def test_inline_helper_oversize_rejected_independently_of_json_limit(self):
        with self.assertRaisesRegex(ValueError, 'limit'):
            recovery._execution_evidence(dict(self.evidence, output='x' * (LIMIT + 1)),
                                         'a', self.fp, self.root, self.state)

    def test_file_reader_requests_only_limit_plus_one(self):
        target = self.state / 'captured.txt'
        content = b'x' * LIMIT
        target.write_bytes(content)
        expected_stat = target.stat()
        real_read, real_fstat = os.read, os.fstat
        reads = []

        def checked_read(fd, size):
            descriptor_stat = real_fstat(fd)
            self.assertEqual((expected_stat.st_dev, expected_stat.st_ino),
                             (descriptor_stat.st_dev, descriptor_stat.st_ino))
            remaining = LIMIT + 1 - sum(len(chunk) for _, _, chunk in reads)
            self.assertGreater(remaining, 0)
            self.assertEqual(min(remaining, 65536), size)
            chunk = real_read(fd, size)
            reads.append((fd, size, chunk))
            return chunk

        with patch.object(recovery.os, 'read', side_effect=checked_read) as reader:
            self.assertEqual(content, recovery._read_bounded(target, 'output'))
        self.assertEqual([65536] * (LIMIT // 65536) + [1],
                         [size for _, size, _ in reads])
        self.assertEqual(LIMIT + 1, sum(size for _, size, _ in reads))
        self.assertEqual(1, len({fd for fd, _, _ in reads}))
        self.assertEqual(b'', reads[-1][2])
        self.assertEqual(len(reads), reader.call_count)

    def test_oversized_stat_rejects_without_read(self):
        target = self.state / 'captured.txt'
        target.write_bytes(b'x' * (LIMIT + 1))
        with target.open('rb') as stream:
            wrapped = MagicMock(wraps=stream)
            wrapped.__enter__.return_value = wrapped
            with patch.object(Path, 'open', return_value=wrapped):
                with self.assertRaisesRegex(ValueError, 'limit'):
                    recovery._read_bounded(target, 'output')
            wrapped.read.assert_not_called()


if __name__ == '__main__':
    unittest.main()
