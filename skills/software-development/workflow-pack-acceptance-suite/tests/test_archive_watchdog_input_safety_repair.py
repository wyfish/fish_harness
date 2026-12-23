"""Input safety, processing budgets and unchanged authorization lineage."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / 'workflow-shared-references/scripts'
sys.path.insert(0, str(SCRIPTS))
import archive_ledger as archive
spec = importlib.util.spec_from_file_location('input_watchdog', SCRIPTS / 'workflow-watchdog.py')
assert spec is not None and spec.loader is not None
watchdog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watchdog)
from gate_enforcer import compute_candidate_fingerprint


class InputSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='archive-watch-input-', dir=Path.home()/'.hermes/cache/scratch')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / '.hermes/state'
        self.state.mkdir(parents=True)
        self.ar = self.root / '.hermes/archive/entry'
        self.ar.mkdir(parents=True)

    def cli(self, script, *args):
        run = subprocess.run([sys.executable, '-B', str(SCRIPTS/script), *map(str,args), '--json'],
                             capture_output=True, text=True, timeout=2)
        self.assertNotIn('Traceback', run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual(1, run.returncode, data)
        return data

    def scan(self):
        return self.cli('workflow-watchdog.py', '--repo', self.root, '--state-dir', self.state, '--since', '2000-01-01')

    def manifest(self):
        return self.cli('archive_ledger.py', 'list', '--archive', self.ar)

    def test_fifo_production_entry_matrix(self):
        for kind in ('manifest', 'record', 'archive-evidence', 'state', 'receipt', 'verification', 'obligations'):
            with self.subTest(kind=kind):
                targets = dict(manifest=self.ar/'manifest.json', record=self.ar/'2026-01-01-fixture/archive-record.md',
                               **{'archive-evidence':self.state/'evidence.pipe', 'state':self.state/'verification.json',
                                  'receipt':self.ar/'receipt.json', 'verification':self.ar/'evidence/verification.json',
                                  'obligations':self.state/'post_fix_obligations.json'})
                target = targets[kind]
                target.parent.mkdir(parents=True, exist_ok=True)
                os.mkfifo(target)
                if kind == 'manifest':
                    self.assertIn('error', self.manifest())
                elif kind == 'record':
                    self.assertIn('error', self.cli('archive_ledger.py', 'show', 'fixture', '--archive', self.ar))
                elif kind == 'archive-evidence':
                    self.assertIn('error', self.cli('archive_ledger.py', 'record', '--change-id', 'fixture', '--route', 'fast',
                                                  '--evidence', self.state, '--candidate-root', self.root, '--archive', self.ar))
                else:
                    if kind == 'verification': (self.ar/'receipt.json').write_text('{}')
                    result = self.scan()
                    self.assertFalse(result['clean'])
                    self.assertTrue(result['scan_error'] or result['post_fix_obligations_corrupt'])
                    if kind == 'verification': (self.ar/'receipt.json').unlink()
                target.unlink()

    def test_malformed_deep_encoding_shape_matrix(self):
        for payload in (b'{bad', b'['*2000+b'0'+b']'*2000, b'\xff', b'null', b'{"entries":[null]}'):
            with self.subTest(payload=payload[:16]):
                (self.ar/'manifest.json').write_bytes(payload)
                self.assertIn('error', self.manifest())
                for path in (self.state/'verification.json', self.ar/'receipt.json', self.state/'post_fix_obligations.json'):
                    path.write_bytes(payload)
                    result = self.scan()
                    self.assertFalse(result['clean'])
                    self.assertTrue(result['scan_error'] or result['post_fix_obligations_corrupt'])
                    path.unlink()

    def test_due_nonstring_fails_closed_even_resolved(self):
        for due in (None, 42, [], {}, True):
            for status in ('pending', 'resolved'):
                with self.subTest(due=due, status=status):
                    (self.state/'post_fix_obligations.json').write_text(json.dumps([dict(due=due,status=status)]))
                    result = self.scan()
                    self.assertFalse(result['clean'])
                    self.assertTrue(result['post_fix_obligations_corrupt'])

    def test_symlink_and_special_descriptors(self):
        normal = self.root/'normal'; normal.write_text('{}')
        link = self.root/'link'; link.symlink_to(normal)
        parent = self.root/'alias'; parent.symlink_to(self.state, target_is_directory=True)
        (self.state/'verification.json').write_text('{}')
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        special = self.root/'socket'; sock.bind(str(special))
        for path in (link, parent/'verification.json', special, self.state, Path('/dev/null')):
            with self.subTest(path=path), self.assertRaises((OSError,ValueError)):
                archive.read_input_text(path)
        for name in ('manifest.json', 'receipt.json'):
            target = self.ar/name; target.symlink_to(normal)
            if name == 'manifest.json': self.assertIn('error', self.manifest())
            else: self.assertTrue(self.scan()['scan_error'])
            target.unlink()
        dangling = self.state/'post_fix_obligations.json'; dangling.symlink_to(self.root/'missing')
        self.assertTrue(self.scan()['post_fix_obligations_corrupt'])

    def test_stream_budget_size_growth_total_and_count(self):
        ev = self.root/'ev'; ev.mkdir()
        (ev/'one').write_bytes(b'abcd')
        (ev/'two').write_bytes(b'efgh')
        with patch.object(archive,'MAX_EVIDENCE_TOTAL_BYTES',7), self.assertRaises(ValueError):
            archive.evidence_digests(ev)
        with patch.object(archive,'MAX_EVIDENCE_FILES',1), self.assertRaises(ValueError):
            archive.evidence_digests(ev)
        with patch.object(archive,'MAX_EVIDENCE_FILE_BYTES',3), self.assertRaises(ValueError):
            archive.evidence_digests(ev)
        with patch.object(archive.os,'read',side_effect=[b'1234',b'5']), self.assertRaises(ValueError):
            archive._stream_input(ev/'one',4,lambda data:None)
        with patch.object(archive,'MAX_METADATA_BYTES',3), self.assertRaises(ValueError):
            archive.read_input_text(ev/'one')

    def test_copy_swap_to_fifo_and_symlink_is_bounded(self):
        source = self.root/'ev'; source.mkdir()
        path = source/'one'; path.write_text('original')
        before = archive.evidence_digests(source)
        for kind in ('fifo', 'symlink'):
            path.unlink()
            if kind == 'fifo': os.mkfifo(path)
            else: path.symlink_to(self.root/'missing')
            target = self.root/kind; target.mkdir()
            with self.assertRaises((OSError,ValueError)):
                archive.safe_copy_evidence(source,target,before)

    def test_descriptor_open_swap_to_fifo_and_parent_symlink(self):
        path = self.root/'race.json'; path.write_text('{}')
        original = archive.os.open
        def replace_before_open(name, flags, *args, **kwargs):
            if name == 'race.json':
                path.unlink(); os.mkfifo(path)
            return original(name, flags, *args, **kwargs)
        with patch.object(archive.os,'open',side_effect=replace_before_open), self.assertRaises(ValueError):
            archive.read_input_text(path)
        path.unlink(); path.write_text('{}')
        directory = self.root/'original'; directory.mkdir()
        (directory/'inside.json').write_text('{}')
        moved = self.root/'moved'
        def replace_parent_after_open(name, flags, *args, **kwargs):
            fd = original(name, flags, *args, **kwargs)
            if name == 'original':
                directory.rename(moved)
                directory.symlink_to(self.state,target_is_directory=True)
            return fd
        with patch.object(archive.os,'open',side_effect=replace_parent_after_open):
            self.assertEqual('{}',archive.read_input_text(directory/'inside.json'))

    def test_record_manifest_special_fails_without_publication(self):
        verification = dict(status='COMPLETE',verdict='SATISFIED',candidate_fingerprint='candidate',lane_id='fixture')
        (self.state/'verification.json').write_text(json.dumps(verification))
        os.mkfifo(self.ar/'manifest.json')
        with patch.object(archive,'archive_precheck',return_value=('candidate',verification)), \
             patch('gate_enforcer.compute_candidate_fingerprint',return_value='candidate'):
            result = archive.record_change('fixture','fast',self.state,self.ar,candidate_root=self.root)
        self.assertIn('error',result)
        self.assertFalse(any(p.name.endswith('-fixture') for p in self.ar.iterdir()))

    def test_five_mib_receipt_state_evidence_and_exact_invalid_lane(self):
        subprocess.run(['git','init',str(self.root)],check=True,capture_output=True)
        (self.root/'app.txt').write_text('candidate')
        subprocess.run(['git','-C',str(self.root),'add','app.txt'],check=True,capture_output=True)
        subprocess.run(['git','-C',str(self.root),'-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                        'commit','-m','input safety fixture'],check=True,capture_output=True)
        fp = compute_candidate_fingerprint(self.root,self.state)
        ev = self.ar/'evidence'; ev.mkdir()
        verification = dict(status='COMPLETE',verdict='SATISFIED',candidate_fingerprint=fp,lane_id='synthetic-lane')
        (ev/'verification.json').write_text(json.dumps(verification))
        blob = b'x'*(5*1024*1024)
        (ev/'large.bin').write_bytes(blob)
        rows = archive.evidence_digests(ev)
        self.assertEqual(hashlib.sha256(blob).hexdigest(),rows['large.bin'])
        receipt = dict(schema_version=2,status='verified_archive',route='fast',candidate_fingerprint=fp,
                       lane_id='synthetic-lane',evidence_files=rows,evidence_digest=archive.digest_mapping(rows))
        text = json.dumps(receipt)
        (self.ar/'receipt.json').write_text(text+' '*(len(blob)-len(text)))
        (self.state/'verification.json').write_text('{}'+' '*(len(blob)-2))
        self.assertEqual(receipt,archive.validate_archive_receipt(self.ar,fp))
        with self.assertRaises(ValueError): archive.validate_archive_receipt(self.ar,'mismatch')
        result = self.scan()
        self.assertEqual(1,result['unauthorized_count'])
        self.assertFalse(result['clean'])
        self.assertTrue(result['scan_error'])
        target = self.root/'copied'; target.mkdir()
        archive.safe_copy_evidence(ev,target,rows)
        self.assertEqual(rows,archive.evidence_digests(target/'evidence'))


if __name__ == '__main__': unittest.main()
