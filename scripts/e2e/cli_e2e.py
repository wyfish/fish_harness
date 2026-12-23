#!/usr/bin/env python3
"""End-to-end CLI + platform feature checks for fish_harness (isolated home/work)."""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLI = [sys.executable, '-B', '-m', 'fish_harness.cli']
BASE = pathlib.Path(tempfile.mkdtemp(prefix='fish_e2e_cli_'))
HOME = (BASE / 'home').resolve()
WORK = (BASE / 'work').resolve()
HOME.mkdir(parents=True)
WORK.mkdir(parents=True)
(ROOT / 'tests' / 'fixtures').resolve()

ENV = dict(os.environ)
ENV['FISH_HARNESS_HOME'] = str(HOME)
ENV['PYTHONPATH'] = str(ROOT / 'src') + (os.pathsep + ENV['PYTHONPATH'] if ENV.get('PYTHONPATH') else '')
ENV.pop('FISH_PROFILE', None)
ENV.pop('FISH_CONSOLE_TOKEN', None)

for _stream in (sys.stdout, sys.stderr):
    try:
        if (getattr(_stream, 'encoding', '') or '').lower().replace('-', '') != 'utf8':
            _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


RESULTS = []


def record(name, ok, detail=''):
    RESULTS.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:800]})
    print(('PASS' if ok else 'FAIL'), name, (':: ' + str(detail)[:220]) if (detail and not ok) else '')


def run(args, input_text=None, cwd=None, expect=0, env_extra=None, timeout=60):
    env = dict(ENV)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(CLI + list(args), input=input_text, cwd=str(cwd or WORK), env=env,
                          capture_output=True, text=True, encoding='utf-8', errors='replace',
                          timeout=timeout)
    if expect is not None and proc.returncode != expect:
        raise AssertionError(f"cmd={' '.join(args)} rc={proc.returncode} expect={expect}\nSTDOUT={proc.stdout[-1500:]}\nSTDERR={proc.stderr[-1500:]}")
    return proc


def check(name, fn):
    try:
        detail = fn()
        record(name, True, detail or '')
        return True
    except Exception as exc:
        record(name, False, f"{type(exc).__name__}: {exc}")
        return False


def t_doctor():
    p = run(['doctor', '--cwd', str(WORK)])
    out = p.stdout
    assert 'fish_harness 0.2.0' in out, out
    assert str(HOME) in out, out
    assert str(WORK) in out, out
    assert 'provider echo' in out or 'provider ' in out, out
    return out.splitlines()[0]


def t_init():
    p = run(['init', '--cwd', str(WORK)])
    cfg = WORK / '.fish_harness' / 'config.json'
    assert cfg.is_file(), p.stdout + p.stderr
    data = json.loads(cfg.read_text())
    assert data['provider'] == 'mock'
    return str(cfg)


def t_run_echo():
    p = run(['run', 'hello e2e run', '--provider', 'echo', '--cwd', str(WORK), '--json'])
    lines = [l for l in p.stdout.splitlines() if l.strip()]
    assert lines and 'echo: hello e2e run' in lines[0], lines[:3]
    events = [json.loads(l) for l in lines[1:] if l.startswith('{')]
    assert any(e.get('type') == 'assistant' or 'hello e2e run' in json.dumps(e, ensure_ascii=False) for e in events), events[:3]
    return len(events)


def t_exec_jsonl():
    p = run(['exec', 'exec e2e stream', '--provider', 'echo', '--cwd', str(WORK)])
    events = []
    for line in p.stdout.splitlines():
        if line.strip().startswith('{'):
            events.append(json.loads(line))
    assert events, p.stdout
    assert any('exec e2e stream' in json.dumps(e, ensure_ascii=False) for e in events), events[:3]
    assert any(e.get('type') == 'assistant_message' for e in events), [e.get('type') for e in events]
    return len(events)


def t_repl():
    p = run(['repl', '--provider', 'echo', '--cwd', str(WORK)],
            input_text='/help\nhello repl\n/quit\n')
    assert 'fish_harness' in p.stdout, p.stdout
    assert '/compact' in p.stdout, p.stdout
    assert 'echo: hello repl' in p.stdout, p.stdout
    return p.stdout[:160]


def t_app_server():
    env = dict(ENV)
    proc = subprocess.Popen(CLI + ['app-server', '--provider', 'echo', '--cwd', str(WORK)], cwd=str(WORK),
                            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace', bufsize=1)
    try:
        def send(obj):
            proc.stdin.write(json.dumps(obj) + '\n')
            proc.stdin.flush()
            want = obj.get('id')
            while True:
                line = proc.stdout.readline().strip()
                if not line:
                    raise AssertionError('no app-server response')
                msg = json.loads(line)
                if msg.get('id') == want:
                    return msg
        r1 = send({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}})
        assert 'result' in r1, r1
        r2 = send({'jsonrpc': '2.0', 'id': 2, 'method': 'thread/start', 'params': {'cwd': str(WORK)}})
        tid = r2['result']['thread_id']
        r3 = send({'jsonrpc': '2.0', 'id': 3, 'method': 'thread/submit', 'params': {'thread_id': tid, 'text': 'hi app-server'}})
        assert 'result' in r3, r3
        r4 = send({'jsonrpc': '2.0', 'id': 4, 'method': 'thread/wait', 'params': {'thread_id': tid, 'timeout': 5}})
        assert 'echo: hi app-server' in json.dumps(r4, ensure_ascii=False), r4
        r5 = send({'jsonrpc': '2.0', 'id': 5, 'method': 'sessions/list', 'params': {}})
        assert 'result' in r5, r5
        r6 = send({'jsonrpc': '2.0', 'id': 6, 'method': 'shutdown', 'params': {}})
        assert 'result' in r6, r6
        return tid
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def t_sessions():
    p = run(['sessions', 'new', '--title', 'E2E Session', '--cwd', str(WORK), '--json'])
    row = json.loads(p.stdout)
    sid = row['id']
    p = run(['sessions', 'list', '--json', '--cwd', str(WORK)])
    assert any(r['id'] == sid for r in json.loads(p.stdout)), p.stdout
    run(['sessions', 'rename', sid, 'E2E Renamed', '--cwd', str(WORK)])
    p = run(['sessions', 'show', sid, '--cwd', str(WORK)])
    assert sid and p.stdout.strip(), p.stdout
    run(['sessions', 'pin', sid, '--cwd', str(WORK)])
    p = run(['sessions', 'list', '--json', '--cwd', str(WORK)])
    row = next(r for r in json.loads(p.stdout) if r['id'] == sid)
    assert row.get('pinned') in (1, True), row
    run(['sessions', 'unpin', sid, '--cwd', str(WORK)])
    p = run(['sessions', 'fork', sid, '--cwd', str(WORK), '--json'])
    fork = json.loads(p.stdout)
    assert fork['id'] != sid
    p = run(['sessions', 'list', '--json', '--cwd', str(WORK)])
    assert any(r['id'] == fork['id'] for r in json.loads(p.stdout))
    p = run(['sessions', 'search', 'e2e', '--json', '--cwd', str(WORK)])
    assert json.loads(p.stdout) == [] or isinstance(json.loads(p.stdout), list)
    p = run(['sessions', 'stats', '--cwd', str(WORK), '--json'])
    assert 'sessions' in json.loads(p.stdout) or isinstance(json.loads(p.stdout), dict), p.stdout
    run(['sessions', 'archive', sid, '--cwd', str(WORK)])
    p = run(['sessions', 'list', '--json', '--cwd', str(WORK)])
    assert all(r['id'] != sid for r in json.loads(p.stdout))
    p = run(['sessions', 'list', '--json', '--all', '--cwd', str(WORK)])
    assert any(r['id'] == sid for r in json.loads(p.stdout))
    run(['sessions', 'unarchive', sid, '--cwd', str(WORK)])
    run(['sessions', 'delete', fork['id'], '--cwd', str(WORK)])
    p = run(['sessions', 'list', '--json', '--cwd', str(WORK)])
    assert all(r['id'] != fork['id'] for r in json.loads(p.stdout))
    return sid


def t_config():
    run(['config', 'set', 'e2e.marker', 'hello-config', '--cwd', str(WORK)])
    p = run(['config', 'get', 'e2e.marker', '--cwd', str(WORK)])
    assert p.stdout.strip() == 'hello-config', p.stdout
    p = run(['config', 'show', '--cwd', str(WORK)])
    assert json.loads(p.stdout)['e2e']['marker'] == 'hello-config', p.stdout
    run(['config', 'unset', 'e2e.marker', '--cwd', str(WORK)])
    p = run(['config', 'get', 'e2e.marker', '--cwd', str(WORK)], expect=1)
    assert 'not found' in p.stderr
    p = run(['config', 'path', '--cwd', str(WORK)])
    assert p.stdout.strip().endswith('config.json')
    run(['config', 'init', '--cwd', str(WORK)])
    return p.stdout.strip()


def t_provider_model():
    plain = BASE / 'plain'
    plain.mkdir(exist_ok=True)
    run(['provider', 'add', 'custom:e2e', '--base-url', 'https://example.invalid/v1',
         '--key-env', 'E2E_FAKE_KEY', '--default-model', 'e2e-model',
         '--models', 'e2e-model,e2e-small', '--cwd', str(plain)])
    p = run(['provider', 'list', '--cwd', str(plain)])
    data = json.loads(p.stdout)
    assert 'custom:e2e' in data['providers'], data
    assert 'E2E_FAKE_KEY' in json.dumps(data), data
    assert 'sk-' not in p.stdout.lower() and 'secret' not in p.stdout.lower()
    p = run(['model', 'set', 'e2e-model', '--provider', 'custom:e2e', '--cwd', str(plain)])
    p = run(['model', 'show', '--cwd', str(plain)])
    show = json.loads(p.stdout)
    assert show['model'] == 'e2e-model' and show['provider'] == 'custom:e2e', show
    p = run(['provider', 'remove', 'custom:e2e', '--force', '--cwd', str(plain)])
    return show


def t_profile():
    p = run(['profile', 'list', '--cwd', str(WORK)])
    assert 'default' in p.stdout or 'demo' not in p.stdout
    run(['profile', 'create', 'demo', '--cwd', str(WORK)])
    p = run(['profile', 'list', '--cwd', str(WORK)])
    assert 'demo' in p.stdout, p.stdout
    run(['profile', 'use', 'demo', '--cwd', str(WORK)])
    p = run(['profile', 'current', '--cwd', str(WORK)])
    assert 'demo' in p.stdout, p.stdout
    p = run(['profile', 'show', 'demo', '--cwd', str(WORK)])
    assert str(HOME) in p.stdout or 'demo' in p.stdout, p.stdout
    # switch back to default before deleting the active profile
    run(['profile', 'use', 'default', '--cwd', str(WORK)])
    run(['profile', 'delete', 'demo', '--force', '--cwd', str(WORK)])
    p = run(['profile', 'list', '--cwd', str(WORK)])
    assert 'demo' not in p.stdout, p.stdout
    return 'demo'


def t_workspace():
    wsdir = (BASE / 'ws_e2e').resolve()
    wsdir.mkdir()
    sub = wsdir / 'sub'
    sub.mkdir()
    (wsdir / 'README.txt').write_text('ws e2e')
    p = run(['workspace', 'add', 'e2e-ws', '--path', str(wsdir), '--description', 'E2E workspace', '--cwd', str(WORK), '--json'])
    ws = json.loads(p.stdout)
    slug = ws.get('slug') or ws['id']
    p = run(['workspace', 'list', '--json', '--cwd', str(WORK)])
    assert any(w.get('slug') == slug for w in json.loads(p.stdout)), p.stdout
    p = run(['workspace', 'show', slug, '--cwd', str(WORK)])
    shown = json.loads(p.stdout)
    shown_path = str(shown.get('primary_path') or shown.get('path') or '')
    assert os.path.normcase(shown_path) == os.path.normcase(str(wsdir)), (shown_path, str(wsdir))
    run(['workspace', 'folder-add', slug, str(sub), '--cwd', str(WORK)])
    p = run(['workspace', 'resolve', str(sub / 'a.txt'), '--cwd', str(WORK)])
    assert slug in p.stdout or str(wsdir) in p.stdout or str(wsdir).lower() in p.stdout.lower(), p.stdout
    p = run(['workspace', 'use', slug, '--cwd', str(WORK)])
    p = run(['workspace', 'current', '--cwd', str(WORK)])
    assert slug in p.stdout, p.stdout
    run(['workspace', 'folder-rm', slug, str(sub), '--cwd', str(WORK)])
    run(['workspace', 'remove', slug, '--cwd', str(WORK)])
    return slug


def t_agent():
    wsdir = (BASE / 'agent_ws').resolve()
    wsdir.mkdir()
    p = run(['workspace', 'add', 'e2e-agent-ws', '--path', str(wsdir), '--cwd', str(WORK), '--json'])
    p = run(['agent', 'create', 'e2e-agent', '--description', 'E2E agent',
             '--persona', 'You are the E2E agent.', '--skills', 'e2e-skill',
             '--toolsets', 'file,shell', '--workspace', 'e2e-agent-ws', '--cwd', str(WORK), '--json'])
    obj = json.loads(p.stdout)
    name = obj.get('name') or 'e2e-agent'
    p = run(['agent', 'list', '--json', '--cwd', str(WORK)])
    rows = json.loads(p.stdout)
    assert any((r.get('name') or r.get('id')) == name for r in rows), rows
    p = run(['agent', 'show', name, '--cwd', str(WORK)])
    assert 'E2E agent' in p.stdout or 'persona' in p.stdout, p.stdout
    run(['agent', 'use', name, '--cwd', str(WORK)])
    p = run(['agent', 'current', '--cwd', str(WORK)])
    assert name in p.stdout, p.stdout
    run(['agent', 'update', name, '--description', 'E2E agent updated', '--cwd', str(WORK)])
    p = run(['agent', 'show', name, '--cwd', str(WORK)])
    assert 'updated' in p.stdout, p.stdout
    run(['agent', 'clear-active', '--cwd', str(WORK)])
    run(['agent', 'rm', name, '--cwd', str(WORK)])
    run(['workspace', 'remove', 'e2e-agent-ws', '--cwd', str(WORK)])
    return name


def make_skill(directory: pathlib.Path, name: str, desc='E2E skill', extra=None):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {desc}\nversion: 1.0.0\n---\n\nDo E2E.\n')
    for rel, content in (extra or {}).items():
        target = directory / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)


def t_skills():
    src = BASE / 'skill_src' / 'e2e-skill'
    make_skill(src, 'e2e-skill', extra={'references/guide.md': 'guide'})
    p = run(['skills', 'install', str(src), '--cwd', str(WORK)])
    p = run(['skills', 'list', '--cwd', str(WORK)])
    assert 'e2e-skill' in p.stdout, p.stdout
    p = run(['skills', 'view', 'e2e-skill', '--cwd', str(WORK)])
    assert 'E2E' in p.stdout or 'e2e-skill' in p.stdout, p.stdout
    p = run(['skills', 'search', 'e2e', '--json', '--cwd', str(WORK)])
    assert any(x.get('name') == 'e2e-skill' for x in json.loads(p.stdout)), p.stdout
    p = run(['skills', 'audit', '--json', '--cwd', str(WORK)])
    assert json.loads(p.stdout).get('ok') is True, p.stdout
    # tamper detection
    installed = HOME / 'skills' / 'e2e-skill' / 'SKILL.md'
    installed.write_text(installed.read_text() + '\ntampered\n')
    p = run(['skills', 'audit', '--json', '--cwd', str(WORK)], expect=1)
    assert json.loads(p.stdout).get('ok') is False, p.stdout
    # taps
    tap = BASE / 'tap_e2e'
    make_skill(tap / 'tap-skill', 'tap-skill', 'Tap skill')
    (tap / 'index.json').write_text(json.dumps({'skills': [{'name': 'tap-skill', 'description': 'Tap skill', 'path': 'tap-skill'}]}))
    run(['skills', 'taps', 'add', 'e2etap', str(tap), '--cwd', str(WORK)])
    p = run(['skills', 'taps', 'list', '--json', '--cwd', str(WORK)])
    assert 'e2etap' in p.stdout, p.stdout
    run(['skills', 'tap-install', 'e2etap', 'tap-skill', '--cwd', str(WORK)])
    p = run(['skills', 'list', '--cwd', str(WORK)])
    assert 'tap-skill' in p.stdout, p.stdout
    run(['skills', 'uninstall', 'e2e-skill', '--cwd', str(WORK)])
    run(['skills', 'uninstall', 'tap-skill', '--cwd', str(WORK)])
    return 'e2e-skill,tap-skill'


def t_plugins():
    pdir = BASE / 'plugin_src' / 'e2e-plugin'
    pdir.mkdir(parents=True)
    (pdir / 'plugin.yaml').write_text('name: e2e-plugin\nversion: 1.0.0\ndescription: E2E plugin\nkind: standalone\nprovides_tools: [e2e_tool]\n')
    (pdir / '__init__.py').write_text('def register(ctx):\n    def tool(args):\n        return "plugin-e2e-ok"\n    ctx.register_tool("e2e_tool", "E2E tool", tool)\n')
    p = run(['plugins', 'install', str(pdir), '--cwd', str(WORK)])
    assert 'e2e-plugin' in p.stdout or p.stdout.strip(), p.stdout+p.stderr
    p = run(['plugins', 'list', '--json', '--cwd', str(WORK)])
    assert any(r['name'] == 'e2e-plugin' for r in json.loads(p.stdout)), p.stdout
    p = run(['plugins', 'show', 'e2e-plugin', '--cwd', str(WORK)])
    assert 'e2e-plugin' in p.stdout, p.stdout
    run(['plugins', 'disable', 'e2e-plugin', '--cwd', str(WORK)])
    p = run(['plugins', 'list', '--json', '--cwd', str(WORK)])
    assert any(r['name'] == 'e2e-plugin' and r['enabled'] is False for r in json.loads(p.stdout)), p.stdout
    run(['plugins', 'enable', 'e2e-plugin', '--cwd', str(WORK)])
    p = run(['plugins', 'loaded', '--cwd', str(WORK)])
    assert 'e2e-plugin' in p.stdout or 'plugins' in p.stdout, p.stdout
    run(['plugins', 'remove', 'e2e-plugin', '--cwd', str(WORK)])
    p = run(['plugins', 'list', '--json', '--cwd', str(WORK)])
    assert all(r['name'] != 'e2e-plugin' for r in json.loads(p.stdout))
    return 'e2e-plugin'


def t_mcp():
    fixture = ROOT / 'tests' / 'fixtures' / 'fake_mcp_server.py'
    assert fixture.is_file(), fixture
    run(['mcp', 'add', 'e2efake', '--command', sys.executable, '--arg', str(fixture),
         '--trust', 'full', '--cwd', str(WORK)])
    p = run(['mcp', 'list', '--json', '--cwd', str(WORK)])
    data = json.loads(p.stdout)
    assert 'e2efake' in data.get('configured', []), data
    p = run(['mcp', 'test', 'e2efake', '--cwd', str(WORK)])
    res = json.loads(p.stdout)
    assert res.get('ok') is True, res
    run(['mcp', 'disable', 'e2efake', '--cwd', str(WORK)])
    p = run(['mcp', 'list', '--json', '--cwd', str(WORK)])
    srv = next(s for s in json.loads(p.stdout)['servers'] if s['name'] == 'e2efake')
    assert srv['enabled'] is False, srv
    run(['mcp', 'enable', 'e2efake', '--cwd', str(WORK)])
    run(['mcp', 'rm', 'e2efake', '--cwd', str(WORK)])
    p = run(['mcp', 'list', '--json', '--cwd', str(WORK)])
    assert 'e2efake' not in json.loads(p.stdout).get('configured', [])
    return 'e2efake'


def t_cron():
    if os.name == 'nt':
        script = BASE / 'cron_job.cmd'
        script.write_text('@echo cron-e2e-ok\r\n', encoding='utf-8')
    else:
        script = BASE / 'cron_job.sh'
        script.write_text('#!/bin/sh\necho cron-e2e-ok\n')
        script.chmod(0o755)
    p = run(['cron', 'add', '--name', 'e2e-cron', '--script', str(script), '--every', '1h', '--cwd', str(WORK), '--json'])
    job = json.loads(p.stdout)
    jid = job['id']
    p = run(['cron', 'list', '--json', '--cwd', str(WORK)])
    assert any(j['id'] == jid for j in json.loads(p.stdout)), p.stdout
    p = run(['cron', 'show', jid, '--cwd', str(WORK)])
    assert jid in p.stdout
    p = run(['cron', 'run', jid, '--cwd', str(WORK), '--provider', 'echo'])
    res = json.loads(p.stdout)
    assert res.get('status') == 'ok', res
    p = run(['cron', 'logs', jid, '--json', '--cwd', str(WORK)])
    assert any('cron-e2e-ok' in json.dumps(x, ensure_ascii=False) for x in json.loads(p.stdout)), p.stdout
    run(['cron', 'pause', jid, '--cwd', str(WORK)])
    p = run(['cron', 'show', jid, '--cwd', str(WORK)])
    assert json.loads(p.stdout)['state'] == 'paused', p.stdout
    run(['cron', 'resume', jid, '--cwd', str(WORK)])
    run(['cron', 'rm', jid, '--cwd', str(WORK)])
    p = run(['cron', 'list', '--json', '--cwd', str(WORK)])
    assert all(j['id'] != jid for j in json.loads(p.stdout))
    return jid


def t_gateway():
    run(['config', 'set', 'gateway', json.dumps({'adapters': {'file1': {'type': 'filequeue'}}}), '--cwd', str(WORK)])
    p = run(['gateway', 'status', '--json', '--cwd', str(WORK)])
    st = json.loads(p.stdout)
    assert 'adapters' in st and 'routes' in st, st
    p = run(['gateway', 'adapters', '--cwd', str(WORK)])
    assert 'memory' in p.stdout and 'filequeue' in p.stdout, p.stdout
    inbox = HOME / 'gateway' / 'file1' / 'inbox.jsonl'
    inbox.parent.mkdir(parents=True, exist_ok=True)
    inbox.write_text(json.dumps({'chat_id': 'f1', 'user_id': 'u1', 'text': 'gateway e2e'}) + '\n')
    p = run(['gateway', 'run', '--once', '--provider', 'echo', '--cwd', str(WORK)])
    res = json.loads(p.stdout)
    assert res.get('processed') == 1, res
    outbox = HOME / 'gateway' / 'file1' / 'outbox.jsonl'
    lines = [json.loads(l) for l in outbox.read_text().splitlines() if l.strip()]
    pending_text = lines[-1].get('text', '')
    import re as _re
    code = _re.search(r'(\d{6})', pending_text)
    assert code, pending_text
    run(['gateway', 'pair-approve', 'file1', code.group(1), '--user', 'u1', '--cwd', str(WORK)])
    with inbox.open('a') as _fh:
        _fh.write(json.dumps({'chat_id': 'f1', 'user_id': 'u1', 'text': 'gateway e2e approved'}) + '\n')
    p = run(['gateway', 'run', '--once', '--provider', 'echo', '--cwd', str(WORK)])
    res = json.loads(p.stdout)
    assert res.get('processed') == 1, res
    lines = [json.loads(l) for l in outbox.read_text().splitlines() if l.strip()]
    assert any('echo: gateway e2e approved' in l.get('text', '') for l in lines), lines
    p = run(['gateway', 'routes', '--cwd', str(WORK)])
    assert isinstance(json.loads(p.stdout), (dict, list)), p.stdout
    return len(lines)


def t_catalog_and_misc():
    p = run(['catalog', 'gpt', '--limit', '5', '--json', '--cwd', str(WORK)])
    assert p.stdout.strip(), p.stdout
    p = run(['map', '--tokens', '1200', '--cwd', str(ROOT)])
    assert 'fish_harness' in p.stdout or p.stdout.strip(), p.stdout
    p = run(['context', '--cwd', str(WORK)])
    assert 'context window' in p.stdout, p.stdout
    p = run(['learn', 'e2e topic', '--dry-run', '--cwd', str(WORK), '--provider', 'echo'])
    assert p.returncode == 0
    p = run(['learning', 'list', '--cwd', str(WORK)])
    assert p.returncode == 0
    return 'catalog/map/context/learn/learning ok'


CHECKS = [
    ('doctor', t_doctor),
    ('init', t_init),
    ('run_echo', t_run_echo),
    ('exec_jsonl', t_exec_jsonl),
    ('repl', t_repl),
    ('app_server', t_app_server),
    ('sessions', t_sessions),
    ('config', t_config),
    ('provider_model', t_provider_model),
    ('profile', t_profile),
    ('workspace', t_workspace),
    ('agent', t_agent),
    ('skills', t_skills),
    ('plugins', t_plugins),
    ('mcp', t_mcp),
    ('cron', t_cron),
    ('gateway', t_gateway),
    ('catalog_misc', t_catalog_and_misc),
]

passed = 0
for name, fn in CHECKS:
    if check(name, fn):
        passed += 1
report = {'passed': passed, 'total': len(CHECKS), 'results': RESULTS,
          'home': str(HOME), 'work': str(WORK)}
pathlib.Path(tempfile.gettempdir(), 'fish_e2e_cli.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(f"\nSUMMARY {passed}/{len(CHECKS)}")
sys.exit(0 if passed == len(CHECKS) else 1)
