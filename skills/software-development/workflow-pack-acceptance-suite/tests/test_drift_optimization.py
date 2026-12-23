"""Negative drift fixtures; isolated scratch, never live authorization."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pytest

from green_fixture_helpers import candidate_command

sys.dont_write_bytecode = True
PACK = Path(__file__).resolve().parents[2]
SCRIPTS = PACK / "workflow-shared-references/scripts"

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

green = load('drift_green', SCRIPTS.parents[1] / 'final-verification/scripts/green_contract_validator.py')
lane = load('drift_lane', SCRIPTS / 'lane_event.py')
archive = load('drift_archive', SCRIPTS / 'archive_ledger.py')
watchdog = load('drift_watchdog', SCRIPTS / 'workflow-watchdog.py')
from gate_enforcer import compute_candidate_fingerprint

class DriftTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='drift-', dir=str(Path.home()/'.hermes/cache/scratch'))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / '.hermes/state'
        self.state.mkdir(parents=True)
        (self.root / 'app.py').write_text('value = 1\n')
        self.command = candidate_command(self.root)
        self.fp = compute_candidate_fingerprint(self.root, self.state)
        from green_fixture_helpers import capture_runner
        captured, machine = capture_runner(self.command, self.root, self.state)
        self.output = captured.stdout + captured.stderr
        self.evidence = dict(command=self.command, cwd=str(self.root), candidate_fingerprint=self.fp, machine=machine,
                             output=self.output, output_normalization="runner-elapsed-v1", exit_code=captured.returncode, tests_total=3, tests_passed=3, tests_failed=0)
        from route_contracts import dependency_context, FINGERPRINT_VERSION
        self.evidence.update(fingerprint_version=FINGERPRINT_VERSION, dependency_context=dependency_context())
        self.report = self.state / 'test.json'
        self.report.write_text(json.dumps(self.evidence))
    def reports(self):
        paths = [self.state / 'a.json', self.state / 'b.json']
        for path in paths: path.write_text(json.dumps(self.evidence))
        return [str(p) for p in paths]
    def emit(self, event, lane_id='a', **kwargs):
        args = argparse.Namespace(event=event, phase='execution', fault=None, provenance='test', route='full', lane_id=lane_id, **kwargs)
        with patch.object(lane, 'EVENT_LOG', self.state / 'events.jsonl'), contextlib.redirect_stdout(io.StringIO()) as out:
            code = 0
            try: lane.emit_event(args)
            except SystemExit as exc: code = exc.code
        return code, json.loads(out.getvalue())
    def test_concurrent_lane_sequence(self):
        from concurrent.futures import ThreadPoolExecutor
        log=self.state/'parallel.jsonl'
        def emit_one(i):
            return lane.append_event(dict(event='lane.ready',phase='execution',fault_class='',route='full',provenance='test',lane_id='parallel',timestamp='2026-10-09T00:00:00Z',idempotency_key=str(i)),log)
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows=list(pool.map(emit_one,range(24)))
        self.assertEqual(list(range(1,25)),sorted(r['sequence'] for r in rows))
        self.assertEqual(24,len(log.read_text().splitlines()))
    def test_watchdog_receipt_candidate_link(self):
        def git(*args):
            return subprocess.run(['git',*args],cwd=self.root,capture_output=True,text=True,check=True).stdout.strip()
        git('init'); git('add','app.py','test_candidate_fixture.py')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','receipt linkage fixture')
        verification=dict(status='COMPLETE',verdict='SATISFIED',candidate_fingerprint=self.fp,lane_id='a')
        (self.state/'verification.json').write_text(json.dumps(verification))
        (self.state/'lane_event.json').write_text(json.dumps({'route': 'full'}))
        with patch.object(archive,'archive_precheck',return_value=(self.fp,verification)):
            result=archive.record_change('linkage-unit','full',self.state,self.state.parent/'archive')
        self.assertEqual('archived',result.get('status'),result)
        # Signature seam isolates content linkage; no fabricated HMAC or live authorization.
        with patch('gate_enforcer._guard_validator',return_value=lambda *a, **k: None):
            scan=watchdog.run_watchdog(self.state,since='2000-01-01',repo=self.root)
        self.assertTrue(scan['clean'],scan)
        (Path(result['archive_path'])/'evidence/test.json').write_text('{}')
        scan=watchdog.run_watchdog(self.state,since='2000-01-01',repo=self.root)
        self.assertFalse(scan['clean']); self.assertTrue(scan['scan_error'])
    def test_positive_bound_provenance(self):
        self.assertEqual('PASS', green.check_test_provenance(str(self.report))[0])
    def test_explicit_workspace_mismatch(self):
        other=self.root/'other'; other.mkdir()
        self.assertEqual('FAIL',green.check_test_provenance(str(self.report),candidate_root=other)[0])
    def test_cache_environment_change_replays(self):
        paths=self.reports(); cache=self.state/'cache.json'
        self.assertEqual('PASS',green.check_workspace_evidence(paths,str(cache))[0])
        with patch.dict(os.environ,{'PYTHONPATH':'changed'}), patch.object(green.subprocess,'run',side_effect=OSError('intentional replay blocker')):
            self.assertEqual('FAIL',green.check_workspace_evidence(paths,str(cache))[0])
    def test_reconciliation_and_retry_key(self):
        _,blocked=self.emit('lane.blocked',idempotency_key='block-1')
        self.assertEqual(0,self.emit('lane.reconciled',blocked_ref=blocked['event_id'])[0])
        self.assertNotEqual(0,self.emit('lane.green',idempotency_key='block-1')[0])
    def test_recovery_stale_ref_rejected(self):
        ledger=self.state/'recovery.jsonl'
        ledger.write_text(json.dumps(dict(schema_version=2,scenario='stale_review',state='recovered',lane_id='a',candidate_fingerprint=self.fp,evidence_refs=['test.json']))+'\n')
        self.report.write_text(json.dumps(dict(self.evidence,candidate_fingerprint='stale')))
        self.assertEqual('FAIL',green.check_recovery_context(str(ledger))[0])
    def test_archive_copy_receipt_and_tamper(self):
        # Unit-only gate seam: not independent approval, and not live authorization.
        verification=dict(status='COMPLETE',verdict='SATISFIED',candidate_fingerprint=self.fp,lane_id='a')
        (self.state/'verification.json').write_text(json.dumps(verification))
        with patch.object(archive,'archive_precheck',return_value=(self.fp,verification)):
            result=archive.record_change('unit-fixture','full',self.state,self.root/'archives')
        self.assertEqual('archived',result.get('status'),result)
        receipt=archive.validate_archive_receipt(result['archive_path'],self.fp)
        self.assertEqual('a',receipt['lane_id'])
        (Path(result['archive_path'])/'evidence/test.json').write_text('{}')
        with self.assertRaises(ValueError): archive.validate_archive_receipt(result['archive_path'],self.fp)
    def test_real_git_commit_fingerprint(self):
        def git(*args):
            return subprocess.run(['git',*args],cwd=self.root,capture_output=True,text=True,check=True).stdout.strip()
        git('init'); git('add','app.py','test_candidate_fixture.py')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','drift fixture')
        commit=git('rev-parse','HEAD')
        self.assertEqual(self.fp,watchdog._commit_candidate(self.root,commit,self.state))
        result=watchdog.run_watchdog(self.state,since='2000-01-01',repo=self.root)
        self.assertFalse(result['clean']); self.assertEqual(1,result['unauthorized_count'])
    def test_candidate_drift_rejected(self):
        (self.root / 'unreviewed.py').write_text('new_surface = True\n')
        self.assertEqual('FAIL', green.check_test_provenance(str(self.report))[0])
    def test_report_candidate_drift_rejected(self):
        paths = self.reports()
        (self.root / 'new.py').write_text('unreviewed = True\n')
        self.assertEqual('FAIL', green.check_workspace_evidence(paths)[0])
    def test_cache_deleted_reports_rejected(self):
        paths = self.reports(); cache = self.state / 'cache.json'
        self.assertEqual('PASS', green.check_workspace_evidence(paths, str(cache))[0])
        for path in paths: Path(path).unlink()
        self.assertEqual('FAIL', green.check_workspace_evidence(paths, str(cache))[0])
    def test_cache_mutated_report_rejected(self):
        paths = self.reports(); cache = self.state / 'cache.json'
        self.assertEqual('PASS', green.check_workspace_evidence(paths, str(cache))[0])
        Path(paths[0]).write_text('{}')
        self.assertEqual('FAIL', green.check_workspace_evidence(paths, str(cache))[0])
    def test_xml_failure_not_pass(self):
        xml = self.state / 'fail.xml'; xml.write_text('<testsuite tests="1" failures="1" errors="0"/>')
        self.assertEqual('FAIL', green.check_test_provenance(None, xml_path=str(xml))[0])
    def test_git_failure_unknown(self):
        with patch.object(green.subprocess, 'run', return_value=subprocess.CompletedProcess([],128,'','not a repo')):
            self.assertNotEqual('PASS', green.check_base_freshness()[0])
    def test_required_baseline_missing(self):
        result = green.evaluate_contract('L3',str(self.report),self.reports(),'main',None)
        self.assertEqual('UNSATISFIED',result['verdict'])
        self.assertIn('regression_check',result['missing'])
    def test_recovery_jsonl_compatible_and_bound(self):
        entry = dict(schema_version=2,scenario='stale_review',state='recovered',result='recovered',lane_id='a',candidate_fingerprint=self.fp,evidence_refs=['test.json'])
        ledger = self.state / 'recovery.jsonl'; ledger.write_text(json.dumps(entry)+'\n')
        self.report.write_text(json.dumps(dict(self.evidence, lane_id='a')))
        self.assertEqual('PASS', green.check_recovery_context(str(ledger))[0])
    def test_legacy_recovery_not_trusted(self):
        ledger = self.state / 'recovery.jsonl'; ledger.write_text(json.dumps(dict(scenario='stale_review',state='recovered',evidence='recovery PASS'))+'\n')
        self.assertNotEqual('PASS',green.check_recovery_context(str(ledger))[0])
    def test_closed_lane_cannot_finish(self):
        self.assertEqual(0,self.emit('lane.closed')[0])
        self.assertNotEqual(0,self.emit('lane.finished')[0])
    def test_duplicate_terminal_idempotent(self):
        self.emit('lane.finished'); self.emit('lane.finished')
        rows = (self.state / 'events.jsonl').read_text().splitlines()
        self.assertEqual(1,len(rows))
    def test_sequence_per_lane(self):
        self.emit('lane.started','a'); _, row=self.emit('lane.started','b')
        self.assertEqual(1,row['sequence'])
    def test_reconcile_requires_blocked_ref(self):
        self.assertNotEqual(0,self.emit('lane.reconciled')[0])
    def test_empty_archive_rejected(self):
        empty=self.root/'empty'; empty.mkdir()
        result=archive.record_change('empty','full',empty,self.root/'archives')
        self.assertIn('error',result)
        self.assertFalse((self.root/'archives').exists())
    def test_unverified_archive_rejected(self):
        result=archive.record_change('unverified','full',self.state,self.root/'archives')
        self.assertIn('error',result)
    def test_watchdog_git_error_not_clean(self):
        result=watchdog.run_watchdog(self.state,repo=self.root)
        self.assertFalse(result['clean'])
    def test_watchdog_corrupt_state_not_authorization(self):
        commit=dict(hash='a'*40,timestamp='2026-10-09T00:00:00+00:00',subject='fixture')
        (self.state/'verification.json').write_text('{broken')
        with patch.object(watchdog,'git_log_since',return_value=[commit]):
            result=watchdog.run_watchdog(self.state,repo=self.root)
        self.assertFalse(result['clean'])
        self.assertEqual(1,result['unauthorized_count'])
    def test_watchdog_unrelated_valid_state_not_authorization(self):
        commit=dict(hash='a'*40,timestamp='2026-10-09T00:00:00+00:00',subject='fixture')
        (self.state/'verification.json').write_text(json.dumps(dict(commit='b'*40,candidate_fingerprint=self.fp,lane_id='old',verdict='SATISFIED')))
        with patch.object(watchdog,'git_log_since',return_value=[commit]):
            result=watchdog.run_watchdog(self.state,repo=self.root)
        self.assertEqual(1,result['unauthorized_count'])

def test_exact_root_state_exclusion_with_external_state(tmp_path):
    root = tmp_path / 'candidate'; root.mkdir()
    external = tmp_path / 'external'; external.mkdir()
    (root / 'source.py').write_text('v = 1\n')
    internal = root / '.hermes/state'; internal.mkdir(parents=True)
    before = compute_candidate_fingerprint(root, external)
    (internal / 'lane_event.json').write_text('{"refresh": true}')
    assert compute_candidate_fingerprint(root, external) == before
    assert compute_candidate_fingerprint(root, internal) == before
    for name in ['state', 'archive', 'nested/.hermes/state']:
        path = root / name; path.mkdir(parents=True)
        (path / 'source.py').write_text('not evidence\n')
        after = compute_candidate_fingerprint(root, external)
        assert after != before
        before = after


@pytest.mark.parametrize("index", range(5))
def test_durable_dependency_context_uses_content_not_mtime(tmp_path, index):
    import route_contracts as contracts
    root = tmp_path / 'pack'; root.mkdir()
    for name in contracts.DEPENDENCY_FILES:
        target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((PACK / name).read_bytes())
    context = contracts.dependency_context(pack_root=root)
    assert contracts.dependency_context_valid(context, pack_root=root)
    target = root / contracts.DEPENDENCY_FILES[index]
    times = (target.stat().st_atime, target.stat().st_mtime)
    target.write_bytes(target.read_bytes() + b'\n')
    os.utime(target, times)
    assert not contracts.dependency_context_valid(context, pack_root=root)


def test_same_process_lane_reloads_manifest(tmp_path):
    import lane_contract_validator as validator
    import route_contracts as contracts
    manifest = contracts.load_route_contracts()
    path = tmp_path / 'route-contracts.json'
    manifest['routes']['full']['entry']['max_files'] = 0
    path.write_text(json.dumps(manifest))
    diff = dict(status='KNOWN', files=1, lines=1, files_list=['app.py'], binary_files=[])
    with patch.object(contracts, 'MANIFEST_PATH', path):
        result = validator.validate_lane('full', tmp_path, diff, 'classification')
    assert not result['valid'] and any('Too many files' in e for e in result['errors'])
    result = validator.validate_lane('full', tmp_path, diff, 'classification')
    assert result['valid'], result


def test_stale_supplied_manifest_cannot_get_current_dependency_context(tmp_path):
    import route_contracts as contracts
    original = contracts.load_route_contracts()
    changed = json.loads(json.dumps(original))
    changed['routes']['full']['entry']['max_files'] = 1
    path = tmp_path / 'route-contracts.json'
    path.write_text(json.dumps(changed))
    with patch.object(contracts, 'MANIFEST_PATH', path):
        with pytest.raises(ValueError, match='STALE'):
            contracts.resolve_mode_contract('full', 'standard', 'classification', original)


def test_all_route_stage_mode_projections_bind_fresh_dependencies(tmp_path):
    import route_contracts as contracts
    manifest = contracts.load_route_contracts()
    projections = []
    for route in manifest['routes']:
        for stage in manifest['stages']:
            for mode in manifest['modes']:
                try:
                    projection = contracts.resolve_mode_contract(route, mode, stage)
                except ValueError:
                    continue
                assert contracts.dependency_context_valid(projection['dependency_context'])
                projections.append(projection)
    assert {p['route'] for p in projections} == set(manifest['routes'])
    with patch.object(contracts, 'dependency_context', return_value={'changed': True}):
        assert all(not contracts.dependency_context_valid(p['dependency_context']) for p in projections)


if __name__ == '__main__': unittest.main()
