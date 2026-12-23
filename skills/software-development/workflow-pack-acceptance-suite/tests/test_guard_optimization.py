"""Isolated guard deployment regressions; never import live Hermes runtime."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

PACK = Path(__file__).resolve().parents[2]
RUNTIME = Path('/Users/yuwang/.hermes/hermes-agent/model_tools.py')
WRAPPER = Path('/Users/yuwang/.hermes/scripts/workflow-watchdog-lianghua.sh')
# Resolved at import time: the ``guard`` fixture monkeypatches HERMES_HOME, which must not
# change where the deployed carrier is looked up.
GUARD_CANDIDATES = (
    Path(os.environ.get('HERMES_L15_PLUGIN_GUARD', str(Path.home() / '.hermes/plugins/l15-workflow-guard/guard.py'))),
    RUNTIME,
)

@pytest.fixture
def guard(tmp_path, monkeypatch):
    monkeypatch.setenv('HERMES_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('HERMES_WORKFLOW_GUARD_SECRET', 'isolated-test-secret')
    monkeypatch.delenv('TOOL_GUARD_MAX_AGE_HOURS', raising=False)
    spec = importlib.util.spec_from_file_location('optimization_guard', PACK / 'scripts/tool-guard.py')
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _guard_source() -> Path:
    """The file that currently carries the native lane_event validators.

    The guard moved out of ``model_tools.py`` (upstream split it into
    ``tools/schemas.py`` + ``tools/calls.py``) into the ``l15-workflow-guard``
    plugin; a re-applied core patch is still accepted as a fallback so this
    suite keeps testing whichever carrier is deployed.
    """
    names = {'_lane_event_signable_payload', '_lane_event_signature_valid', '_check_lane_event_token'}
    for candidate in GUARD_CANDIDATES:
        if not candidate.is_file():
            continue
        try:
            defined = {n.name for n in ast.parse(candidate.read_text()).body if isinstance(n, ast.FunctionDef)}
        except SyntaxError:
            continue
        if names <= defined:
            return candidate
    raise AssertionError('no carrier defines the native lane_event validators: ' + ', '.join(str(c) for c in GUARD_CANDIDATES))


@pytest.fixture
def native():
    names = {'_lane_event_signable_payload', '_lane_event_signature_valid', '_check_lane_event_token'}
    source = _guard_source()
    tree = ast.parse(source.read_text())
    # `_check_lane_event_token` imports its helpers locally but reads the
    # module-level `from datetime import UTC`. The extracted function needs that
    # name in the harness namespace, otherwise the TTL branch raises NameError
    # and the "every decision field is signed" assertion never runs.
    ns = {'_VALID_LANE_ROUTES': frozenset({'fast','lean','full','exploratory','investigation','audit','hotfix','ai_release'}),
          'UTC': timezone.utc}
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[]), str(source), 'exec'), ns)
    return ns

def event(guard, tmp_path):
    state = tmp_path / '.hermes/state'
    return guard.write_lane_event(state, 'full', 'task|with delimiter', 'session-test', 'verified-nonce', str(tmp_path))

def native_check(native, tmp_path, value):
    token = tmp_path / '.hermes/state/lane_event.json'
    token.write_text(json.dumps(value))
    return native['_check_lane_event_token'](token, tmp_path, b'isolated-test-secret')

@pytest.mark.parametrize('field,value', [('session_id','altered'),('router_engagement','altered'),('version','1.3')])
def test_all_decision_fields_signed(guard, native, tmp_path, field, value):
    data = event(guard, tmp_path)
    assert native_check(native, tmp_path, data) is None
    data[field] = value
    assert native_check(native, tmp_path, data) is not None

@pytest.mark.parametrize('alias', ['timestamp','created_at','ts'])
def test_unsigned_timestamp_alias_rejected(guard, native, tmp_path, alias):
    data = event(guard, tmp_path)
    data[alias] = datetime.now(timezone.utc).isoformat()
    assert native_check(native, tmp_path, data) is not None

@pytest.mark.parametrize('mutation', ['stale','missing_engagement','legacy','bad_timestamp','naive','array','bad_sig','future','wrong_root'])
def test_status_block_check_unlock_fail_closed(guard, tmp_path, monkeypatch, mutation):
    data = event(guard, tmp_path)
    if mutation == 'stale': data['recorded_at'] = (datetime.now(timezone.utc)-timedelta(days=7)).isoformat()
    if mutation == 'missing_engagement': data['router_engagement'] = 'MISSING'
    if mutation == 'legacy': data['version'] = '1.3'
    if mutation == 'bad_timestamp': data['recorded_at'] = 13
    if mutation == 'naive': data['recorded_at'] = datetime.now().isoformat()
    if mutation == 'bad_sig': data['sig'] = '0'*64
    if mutation == 'future': data['recorded_at'] = (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    if mutation == 'wrong_root': data['project_root'] = str(tmp_path / 'other')
    if mutation not in ('array','bad_sig'): guard._sign_lane_event(data)
    if mutation == 'array': data = []
    (tmp_path / '.hermes/state/lane_event.json').write_text(json.dumps(data))
    monkeypatch.chdir(tmp_path)
    args = type('Args', (), {'cwd':str(tmp_path), 'verbose':False, 'format':'json'})()
    assert guard.cmd_status(args) != 0
    assert guard.cmd_block(args) != 0
    assert guard.cmd_check(args) != 0
    assert guard.cmd_unlock(args) != 0

def test_valid_authorization_allows_post_record_edits(guard, tmp_path, monkeypatch, capsys):
    event(guard, tmp_path)
    (tmp_path/'app.py').write_text('x = 1\n')
    monkeypatch.chdir(tmp_path)
    args = type('Args', (), {'verbose':False, 'format':'json'})()
    assert guard.cmd_block(args) == 0
    assert guard.cmd_check(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['clean'] is True

@pytest.mark.parametrize('report,rc,expected', [
    ({'clean':True,'unauthorized_count':0,'overdue_obligations_count':0},0,0),
    ({'clean':False,'unauthorized_count':0,'overdue_obligations_count':0,'post_fix_obligations_corrupt':True},1,1),
    ({'clean':False,'unauthorized_count':0,'overdue_obligations_count':0,'scan_error':'bad git'},2,2),
    ({'clean':True,'unauthorized_count':0,'overdue_obligations_count':0,'scan_error':'bad git'},0,1),
    ('not-json',0,2),
    ([],0,2),
    ({'clean':True,'unauthorized_count':'0','overdue_obligations_count':0},0,2),
    ({'clean':True,'unauthorized_count':0,'overdue_obligations_count':0},1,1),
])
def test_real_wrapper_isolated_home(tmp_path, report, rc, expected):
    home = tmp_path/'home'; scripts = home/'.hermes/scripts'; scripts.mkdir(parents=True)
    text = report if isinstance(report,str) else json.dumps(report)
    (scripts/'workflow-watchdog.py').write_text('import sys\nprint('+repr(text)+')\nsys.exit('+str(rc)+')\n')
    bin_dir = tmp_path/'bin'; bin_dir.mkdir()
    notify = bin_dir/'osascript'; notify.write_text('#!/bin/sh\nexit 0\n'); notify.chmod(0o755)
    env = dict(os.environ, HOME=str(home), PATH=str(bin_dir)+':'+os.environ['PATH'])
    result = subprocess.run(['bash',str(WRAPPER)],env=env,text=True,capture_output=True)
    assert result.returncode == expected, result.stdout+result.stderr
    if expected == 0: assert not result.stdout
    else: assert result.stdout or result.stderr

@pytest.mark.parametrize('guard_rc,missing', [(1,False),(0,True)])
def test_hook_blocks_guard_failure_and_missing_audit(tmp_path, guard_rc, missing):
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    scripts=tmp_path/'scripts'; scripts.mkdir()
    (scripts/'tool-guard.py').write_text('import sys\nsys.exit('+str(guard_rc)+')\n')
    if not missing:
        audit=scripts/'run-pack-audit.sh'; audit.write_text('#!/bin/sh\nexit 0\n'); audit.chmod(0o755)
    result=subprocess.run(['bash',str(PACK/'scripts/pre-commit-hook.sh')],cwd=tmp_path,text=True,capture_output=True)
    assert result.returncode != 0

def test_installed_pack_hook_matches_source():
    assert (PACK/'.git/hooks/pre-commit').read_bytes() == (PACK/'scripts/pre-commit-hook.sh').read_bytes()
