#!/usr/bin/env python3
"""End-to-end HTTP API checks against the real desktop_backend process."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
CLI = [sys.executable, '-B', '-m', 'fish_harness.cli']
BASE = pathlib.Path(tempfile.mkdtemp(prefix='fish_e2e_api_'))
HOME = (BASE / 'home').resolve()
WORK = (BASE / 'work').resolve()
HOME.mkdir(parents=True)
WORK.mkdir(parents=True)
(WORK / 'docs').mkdir()
(WORK / 'docs' / 'notes.md').write_text('# Notes\nR34_LIBRARY_MARKER\nhttps://example.com/e2e-link\n', encoding='utf-8')
(WORK / 'src').mkdir()
(WORK / 'src' / 'app.py').write_text("print('r34')\n", encoding='utf-8')
(WORK / 'images').mkdir()
(WORK / 'images' / 'pic.png').write_bytes(base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII='))
(WORK / 'a.txt').write_text('hello\nworld\n', encoding='utf-8')
(WORK / '.hidden').write_text('hidden', encoding='utf-8')
(WORK / 'blob.bin').write_bytes(b'\x00\x01\xffBINARY')

ENV = dict(os.environ)
ENV['FISH_HARNESS_HOME'] = str(HOME)
ENV['FISH_CONSOLE_TOKEN'] = 'e2e-token-r43'
ENV['PYTHONPATH'] = str(ROOT / 'src') + (os.pathsep + ENV['PYTHONPATH'] if ENV.get('PYTHONPATH') else '')
TOKEN = ENV['FISH_CONSOLE_TOKEN']
ENV.pop('FISH_PROFILE', None)
proc = subprocess.Popen(CLI + ['desktop-backend', '--home', str(HOME), '--cwd', str(WORK),
                               '--port', '0', '--provider', 'echo', '--model', 'echo'],
                        cwd=str(WORK), env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, encoding='utf-8', errors='replace')
port = None
line = ''
for _ in range(60):
    line = proc.stdout.readline()
    if line.startswith('FISH_CONSOLE_PORT='):
        port = int(line.strip().split('=', 1)[1])
        break
if port is None:
    raise SystemExit(f'backend did not start: {line!r} stderr={proc.stderr.read()[-1000:]}')
BASEURL = f'http://127.0.0.1:{port}'
API = BASEURL + '/api/v1'
for _stream in (sys.stdout, sys.stderr):
    try:
        if (getattr(_stream, 'encoding', '') or '').lower().replace('-', '') != 'utf8':
            _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


RESULTS = []


def record(name, ok, detail=''):
    RESULTS.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:800]})
    print(('PASS' if ok else 'FAIL'), name, (':: ' + str(detail)[:240]) if (detail and not ok) else '')


def req(method, path, payload=None, expect=None, raw=False, timeout=30):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Content-Type': 'application/json'} if data is not None else {}
    headers['X-Fish-Token'] = TOKEN
    request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode('utf-8', errors='replace')
            status = response.status
    except urllib.error.HTTPError as exc:
        text = exc.read().decode('utf-8', errors='replace')
        status = exc.code
    body = text if raw else (json.loads(text or 'null') if text.strip().startswith(('{', '[', '"')) or text.strip() in ('null', 'true', 'false') else text)
    if expect is not None:
        allowed = (expect,) if isinstance(expect, int) else tuple(expect)
        assert status in allowed, f'{method} {path} -> {status}: {body}'
    return status, body


def get(path, expect=200):
    return req('GET', path, expect=expect)[1]


def post(path, body=None, expect=None):
    status, data = req('POST', path, body if body is not None else {}, expect=expect)
    return data


def put(path, body, expect=200):
    return req('PUT', path, body, expect=expect)[1]


def delete(path, expect=200):
    return req('DELETE', path, expect=expect)[1]


def check(name, fn):
    try:
        detail = fn()
        record(name, True, detail or '')
        return True
    except Exception as exc:
        record(name, False, f'{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}')
        return False


def t_overview():
    o = get('/overview')
    assert o['version'] == '0.2.0' and o['provider'] == 'echo', o
    for key in ('sessions', 'agents', 'workspaces', 'skills', 'plugins', 'cron_jobs', 'mcp_servers', 'gateway_routes', 'home'):
        assert key in o, key
    d = get('/doctor')
    assert d['home'] == str(HOME) and 'sandbox' in d and 'python' in d, d
    return o['home']


def t_sessions_chat():
    first = post('/chat', {'text': 'hello api e2e'})
    assert first['reply'] == 'echo: hello api e2e', first
    sid = first['session_id']
    rows = get('/sessions')
    assert rows[0]['id'] == sid and rows[0]['source'] == 'desktop', rows[:2]
    again = post(f'/sessions/{sid}/chat', {'text': 'second turn'})
    assert again['reply'] == 'echo: second turn' and again['session_id'] == sid, again
    detail = get(f'/sessions/{sid}')
    types = [e['type'] for e in detail['events']]
    assert 'user_message' in types and 'assistant_message' in types, types
    hits = get('/sessions/search?q=' + urllib.parse.quote('hello api'))
    assert any(h['session_id'] == sid for h in hits), hits
    post(f'/sessions/{sid}/rename', {'title': 'API Renamed'})
    assert get(f'/sessions/{sid}')['session']['title'] == 'API Renamed'
    post(f'/sessions/{sid}/pin', {'pinned': True})
    assert get(f'/sessions/{sid}')['session']['pinned'] is True
    post(f'/sessions/{sid}/archive', {'archived': True})
    assert all(r['id'] != sid for r in get('/sessions'))
    assert any(r['id'] == sid for r in get('/sessions?all=1'))
    post(f'/sessions/{sid}/archive', {'archived': False})
    fork = post(f'/sessions/{sid}/fork')
    assert fork['parent_id'] == sid
    export = req('GET', f'/sessions/{sid}/export', raw=True)[1]
    assert 'API Renamed' in str(export) or 'hello api' in str(export), str(export)[:200]
    delete(f'/sessions/{fork["id"]}')
    return sid


def t_stream_and_sse():
    row = post('/sessions', {'title': 'stream api'}, expect=201)
    sid = row['id']
    handle = post(f'/sessions/{sid}/chat/stream', {'text': 'hello stream api'})
    job = handle['job_id']
    events = []
    last = 0
    deadline = time.time() + 10
    while time.time() < deadline:
        payload = get(f'/runs/{job}?since={last}')
        for ev in payload.get('events') or []:
            events.append(ev)
            last = max(last, ev.get('seq') or 0)
        if payload.get('status') != 'running':
            break
        time.sleep(0.05)
    assert payload['status'] == 'completed' and payload['reply'] == 'echo: hello stream api', payload
    types = [e['type'] for e in events]
    assert types.count('assistant_delta') >= 2 and 'assistant_message' in types and 'turn_completed' in types, types
    deltas = ''.join(e['data'].get('text', '') for e in events if e['type'] == 'assistant_delta')
    assert deltas == 'echo: hello stream api', deltas
    # Raw SSE stream
    handle2 = post(f'/sessions/{sid}/chat/stream', {'text': 'hello sse'})
    job2 = handle2['job_id']
    request = urllib.request.Request(f'{API}/runs/{job2}/stream?since=0',
                                     headers={'Accept': 'text/event-stream', 'X-Fish-Token': TOKEN})
    frames = []
    with urllib.request.urlopen(request, timeout=15) as resp:
        ctype = resp.headers.get('Content-Type', '')
        for raw_line in resp:
            line = raw_line.decode('utf-8', errors='replace').strip()
            if line.startswith('event:') or line.startswith('data:'):
                frames.append(line)
            if line.startswith('event: done'):
                break
    assert 'text/event-stream' in ctype, ctype
    assert any(f.startswith('event: update') for f in frames) and any(f.startswith('event: done') for f in frames), frames[:6]
    # errors
    req('POST', f'/sessions/{sid}/chat/stream', {'text': '  '}, expect=400)
    req('POST', '/sessions/missing/chat/stream', {'text': 'hi'}, expect=404)
    req('GET', '/runs/missing', expect=404)
    req('POST', f'/runs/{job}/steer', {'text': ''}, expect=400)
    return job


def t_agents_sections():
    s1 = post('/agents/sections', {'name': 'E2E客户'}, expect=(200, 201))
    s2 = post('/agents/sections', {'name': 'E2E开发'}, expect=(200, 201))
    listing = get('/agents/sections')
    assert any(s['id'] == s1['id'] for s in listing.get('sections', listing) if isinstance(s, dict)), listing
    put('/agents/' if False else f'/agents/sections/{s1["id"]}', {'name': 'E2E重点客户'})
    post(f'/agents/sections/{s2["id"]}/move', {'delta': -1})
    spec = post('/agents', {'name': 'api-e2e-agent', 'description': 'api e2e', 'persona': 'You are API E2E.',
                            'provider': 'echo', 'model': 'echo', 'toolsets': ['file'],
                            'skills': [], 'section_id': s1['id']}, expect=(200, 201))
    assert spec['name'] == 'api-e2e-agent', spec
    detail = get('/agents/api-e2e-agent')
    assert 'API E2E' in detail.get('persona', ''), detail
    put('/agents/api-e2e-agent', {'description': 'api e2e updated'})
    assert get('/agents/api-e2e-agent')['description'] == 'api e2e updated'
    post('/agents/api-e2e-agent/use')
    assert get('/agents/current')['name'] == 'api-e2e-agent'
    req('DELETE', '/agents/api-e2e-agent', expect=409)
    post('/agents/clear-active')
    delete('/agents/api-e2e-agent')
    delete(f'/agents/sections/{s1["id"]}')
    delete(f'/agents/sections/{s2["id"]}')
    return 'agent+sections'


def t_workspaces():
    extra = (BASE / 'extra').resolve()
    extra.mkdir()
    ws = post('/workspaces', {'name': 'api-ws', 'path': str(WORK), 'description': 'api main'}, expect=(200, 201))
    assert ws['slug'] == 'api-ws', ws
    post('/workspaces/api-ws/folders', {'path': str(extra)})
    detail = get('/workspaces/api-ws')
    assert len(detail['folders']) == 1, detail
    resolved = post('/workspaces/resolve', {'path': str(extra / 'sub' / 'file.txt')})
    assert resolved['slug'] == 'api-ws', resolved
    post('/workspaces/api-ws/use')
    assert get('/workspaces/current')['slug'] == 'api-ws'
    delete('/workspaces/api-ws/folders?path=' + urllib.parse.quote(str(extra)))
    delete('/workspaces/api-ws')
    return 'api-ws'


def t_agent_chat_binding():
    post('/workspaces', {'name': 'api-ws', 'path': str(WORK)}, expect=(200, 201))
    post('/agents', {'name': 'binder', 'persona': 'p', 'provider': 'echo', 'model': 'echo',
                     'workspace': 'api-ws'}, expect=(200, 201))
    bound = post('/chat', {'text': 'hi bound api', 'agent': 'binder'})
    assert bound['reply'] == 'echo: hi bound api', bound
    row = [r for r in get('/sessions') if r['id'] == bound['session_id']][0]
    assert row.get('agent') == 'binder', row
    post('/agents/clear-active')
    delete('/agents/binder')
    delete('/workspaces/api-ws')
    return bound['session_id']


def t_cron_templates_logs():
    templates = get('/cron/templates')['templates']
    ids = {t['id'] for t in templates}
    assert len(templates) >= 5 and 'daily-brief' in ids and 'repo-health' in ids, ids
    req('POST', '/cron/from-template', {}, expect=400)
    req('POST', '/cron/from-template', {'template_id': 'missing'}, expect=404)
    job = post('/cron/from-template', {'template_id': 'daily-brief', 'name': 'API每日简报'}, expect=201)
    assert job['name'] == 'API每日简报' and '每日简报' in job['prompt'], job
    script_job = post('/cron', {'name': 'api log detail', 'schedule': 'every 30m', 'script': 'echo R34_LOG_OK'}, expect=201)
    result = post(f'/cron/{script_job["id"]}/run')
    assert result['status'] == 'ok' and 'R34_LOG_OK' in result['output'], result
    logs = get(f'/cron/{script_job["id"]}/logs')
    assert logs and logs[0].get('duration_ms') is not None, logs
    detail = get(f'/cron/{script_job["id"]}/logs/{result["execution_id"]}')
    assert 'R34_LOG_OK' in detail['output'] and detail['exit_code'] == 0, detail
    assert post(f'/cron/{script_job["id"]}/pause')['state'] == 'paused'
    assert post(f'/cron/{script_job["id"]}/resume')['state'] == 'scheduled'
    fail_script = ('echo R34_BOOM 1>&2 & exit /b 7' if sys.platform == 'win32'
                   else 'echo R34_BOOM >&2; exit 7')
    fail_job = post('/cron', {'name': 'API失败任务', 'schedule': 'every 1h',
                              'script': fail_script}, expect=201)
    fres = post(f'/cron/{fail_job["id"]}/run')
    assert fres['status'] == 'error' and ('R34_BOOM' in ((fres.get('error') or '') + (fres.get('output') or '')) or 'code 7' in (fres.get('error') or '')), fres
    inbox = get('/inbox')
    item = next((i for i in inbox['items'] if i['id'] == fail_job['id']), None)
    assert item and item['unread'] is True and item['status'] == 'error' and item['last_error'], item
    for j in (job, script_job, fail_job):
        delete(f'/cron/{j["id"]}')
    return len(templates)


def make_skill(directory: pathlib.Path, name: str, desc='E2E API skill'):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {desc}\nversion: 1.0.0\n---\n\nBody.\n')
    (directory / 'references').mkdir(exist_ok=True)
    (directory / 'references' / 'guide.md').write_text('GUIDE_MARKER\n')


def t_skills():
    src = BASE / 'skill_api_src'
    make_skill(src, 'api-skill')
    rec = post('/skills/install', {'source': str(src)}, expect=(200, 201))
    assert rec['name'] == 'api-skill', rec
    entries = get('/skills')
    assert any(e['name'] == 'api-skill' for e in entries), entries
    detail = get('/skills/api-skill')
    assert 'refs' in detail or 'files' in detail, detail
    files = detail.get('files') or []
    assert any((f.get('path') if isinstance(f, dict) else f) == 'references/guide.md' for f in files), files
    file_data = get('/skills/api-skill/file?path=references/guide.md')
    assert 'GUIDE_MARKER' in (file_data.get('content') or ''), file_data
    req('GET', '/skills/api-skill/file?path=../../etc/passwd', expect=(400, 404))
    assert get('/skills/audit')['ok'] is True
    post('/skills/update', {'name': 'api-skill'})
    delete('/skills/api-skill')
    assert all(e['name'] != 'api-skill' for e in get('/skills'))
    # tap
    tap = BASE / 'tap_api'
    make_skill(tap / 'tap-skill', 'tap-skill', 'from tap')
    (tap / 'index.json').write_text(json.dumps({'skills': [{'name': 'tap-skill', 'description': 'from tap', 'path': 'tap-skill'}]}))
    post('/skills/taps', {'name': 'apitap', 'location': str(tap)}, expect=(200, 201))
    assert 'apitap' in get('/skills/taps')
    hits = get('/skills?query=tap-skill')
    assert any(h.get('source') == 'apitap' for h in hits), hits
    post('/skills/taps/apitap/install', {'skill': 'tap-skill'}, expect=(200, 201))
    assert any(e['name'] == 'tap-skill' for e in get('/skills'))
    delete('/skills/taps/apitap')
    delete('/skills/tap-skill')
    return 'skills+tap'


def t_plugins():
    pdir = BASE / 'plugin_api'
    pdir.mkdir(parents=True)
    (pdir / 'plugin.json').write_text(json.dumps({'name': 'api-plugin', 'version': '1.0.0', 'description': 'd'}))
    (pdir / '__init__.py').write_text("def register(ctx):\n    ctx.register_command('api', lambda arg='': 'ok')\n")
    post('/plugins/install', {'source': str(pdir)}, expect=(200, 201))
    rows = get('/plugins')
    assert any(r['name'] == 'api-plugin' and r['enabled'] for r in rows), rows
    detail = get('/plugins/api-plugin')
    assert detail['manifest']['version'] == '1.0.0', detail
    post('/plugins/api-plugin/disable')
    assert get('/plugins/api-plugin')['enabled'] is False
    post('/plugins/api-plugin/enable')
    assert get('/plugins/api-plugin')['enabled'] is True
    delete('/plugins/api-plugin')
    assert all(r['name'] != 'api-plugin' for r in get('/plugins'))
    return 'api-plugin'


def t_mcp():
    fixture = ROOT / 'tests' / 'fixtures' / 'fake_mcp_server.py'
    post('/mcp', {'name': 'fake', 'command': sys.executable, 'args': [str(fixture)]}, expect=(200, 201))
    servers = get('/mcp')['servers']
    assert any(s['name'] == 'fake' for s in servers), servers
    result = post('/mcp/fake/test')
    assert result['ok'] is True and 'echo' in result.get('tools', []), result
    logs = get('/mcp/logs?limit=20')
    assert 'events' in logs or isinstance(logs, (list, dict)), logs
    post('/mcp/fake/disable')
    assert next(s for s in get('/mcp')['servers'] if s['name'] == 'fake')['enabled'] is False
    post('/mcp/fake/enable')
    delete('/mcp/fake')
    assert all(s['name'] != 'fake' for s in get('/mcp')['servers'])
    return 'mcp'


def t_models_profiles_config():
    assert get('/models')['provider'] == 'echo'
    post('/providers', {'name': 'corp', 'base_url': 'http://127.0.0.1:9/v1', 'key_env': 'CORP_KEY',
                        'default_model': 'm1', 'models': ['m1', 'm2']}, expect=(200, 201))
    providers = get('/providers')['providers']
    assert providers['corp']['default_model'] == 'm1', providers
    assert 'CORP_KEY' in json.dumps(providers)
    post('/models/set', {'model': 'm1', 'provider': 'custom:corp'})
    info = get('/models')
    assert (info['model'], info['provider']) == ('m1', 'custom:corp'), info
    req('DELETE', '/providers/corp', expect=409)
    delete('/providers/corp?force=1')
    post('/models/set', {'model': 'echo', 'provider': 'echo'})
    post('/config/set', {'key': 'theme.name', 'value': 'dark'})
    assert get('/config')['theme']['name'] == 'dark'
    post('/config/unset', {'key': 'theme.name'})
    assert 'theme' not in get('/config')
    profiles = get('/profiles')
    assert 'default' in profiles['profiles']
    post('/profiles', {'name': 'p1'}, expect=(200, 201))
    post('/profiles/p1/use')
    assert get('/profiles')['current'] == 'p1'
    assert get('/overview')['home'] == str(HOME / 'profiles' / 'p1')
    post('/config/set', {'key': 'model', 'value': 'profile-model'})
    assert get('/config')['model'] == 'profile-model'
    post('/profiles/default/use')
    assert get('/profiles')['current'] == 'default'
    assert get('/config').get('model') != 'profile-model'
    delete('/profiles/p1')
    return 'models+profiles+config'


def t_connections():
    apps = get('/connections/apps')
    assert apps['categories'] and any(a['slug'] == 'gmail' for a in apps['apps']), apps['categories'][:1]
    secret = 'SECRET-TOKEN-MATERIAL-R34'
    account = post('/connections/apps/gmail/connect',
                   {'alias': 'E2E邮箱', 'credentials': {'token': secret}}, expect=(200, 201))
    assert secret not in json.dumps(account), account
    aid = account['id']
    assert secret not in json.dumps(get('/connections/apps'))
    renamed = post(f'/connections/apps/gmail/accounts/{aid}/rename', {'alias': 'E2E老板邮箱'})
    assert renamed['alias'] == 'E2E老板邮箱', renamed
    post('/connections/apps/gmail/disconnect', {'account_id': aid})
    assert get('/connections/apps')['accounts'] == []
    local = post('/connections/apps/aws-knowledge/connect', {'alias': 'AWS E2E'}, expect=(200, 201))
    assert local['slug'] == 'aws-knowledge'
    req('POST', '/connections/apps/gmail/connect', {'credentials': {}}, expect=400)
    req('POST', '/connections/apps/unknown/connect', {'credentials': {'token': 'x'}}, expect=404)
    msg = get('/connections/messaging')
    assert any(p['id'] == 'telegram' for p in msg['platforms']), msg['platforms'][:2]
    token = '999:bot-secret-r34'
    plat = put('/connections/messaging/telegram', {'enabled': False, 'env': {'TELEGRAM_BOT_TOKEN': token}})
    assert plat['state'] == 'disabled' and token not in json.dumps(plat), plat
    plat = put('/connections/messaging/telegram', {'enabled': True, 'env': {'TELEGRAM_ALLOWED_USERS': '1001,1002'}})
    assert plat['state'] == 'connected', plat
    plat = put('/connections/messaging/telegram', {'clear_env': ['TELEGRAM_ALLOWED_USERS']})
    req('PUT', '/connections/messaging/telegram', {'env': {'BOGUS': '1'}}, expect=400)
    req('PUT', '/connections/messaging/pigeon', {'enabled': True}, expect=404)
    sys.path.insert(0, str(ROOT / 'src'))
    from fish_harness.im import PairingStore
    PairingStore(HOME).generate_code('telegram', '42', 'Ada')
    platform = get('/connections/messaging/telegram')
    assert any(p['user_id'] == '42' for p in platform.get('pending', [])), platform.get('pending')
    platform = post('/connections/messaging/telegram/pairing/approve', {'user_id': '42'})
    assert platform.get('pending') == [] and platform.get('approved'), platform
    platform = post('/connections/messaging/telegram/pairing/revoke', {'user_id': '42'})
    assert platform.get('approved') == [], platform
    return 'connections'


def t_library_panel():
    post('/chat', {'text': 'see https://example.com/e2e-link for details'})
    lib = get('/library')
    labels = {i['label'] for i in lib['files']}
    assert {'notes.md', 'app.py', 'pic.png'} <= labels, labels
    assert any('https://example.com/e2e-link' == l['value'] for l in lib['links']), lib['links']
    q = get('/library?q=notes')
    assert [i['label'] for i in q['files']] == ['notes.md'], q['files']
    preview = get('/library/preview?path=docs/notes.md')
    assert preview['kind'] == 'markdown' and 'R34_LIBRARY_MARKER' in preview['content'], preview
    img = get('/library/preview?path=images/pic.png')
    assert img['kind'] == 'image' and img['mime'] == 'image/png' and img['base64'], img
    req('GET', '/library/preview?path=../etc/passwd', expect=400)
    req('GET', '/library/preview?path=/etc/passwd', expect=400)
    req('GET', '/library/preview?path=missing.txt', expect=404)
    req('GET', '/library?path=../outside', expect=400)
    files = get('/workspace/files')
    names = [e['name'] for e in files['entries']]
    assert 'docs' in names and '.hidden' not in names and files['entries'][0]['is_dir'], names
    content = get('/workspace/file?path=docs/notes.md')
    assert content['kind'] == 'markdown' and 'R34_LIBRARY_MARKER' in content['content'], content
    blob = get('/workspace/file?path=blob.bin')
    assert blob['kind'] == 'binary', blob
    req('GET', '/workspace/file?path=../outside.txt', expect=400)
    req('GET', '/workspace/file?path=missing.txt', expect=404)
    # git changes
    def git(*args):
        subprocess.run(['git', *args], cwd=WORK, check=True, capture_output=True, text=True)
    git('init', '-q')
    git('config', 'user.email', 'e2e@example.com')
    git('config', 'user.name', 'E2E')
    git('add', 'a.txt', 'docs/notes.md')
    git('commit', '-qm', 'initial')
    (WORK / 'a.txt').write_text('hello\nworld r34 changed\n', encoding='utf-8')
    (WORK / 'new.txt').write_text('brand new r34\n', encoding='utf-8')
    changes = get('/workspace/changes')
    assert changes['git'] is True
    by = {f['path']: f for f in changes['files']}
    assert by['a.txt']['status'] == 'M' and by['new.txt']['status'] == '??', by
    diff = get('/workspace/diff?path=a.txt')
    assert 'world r34 changed' in diff['diff'], diff
    newdiff = get('/workspace/diff?path=new.txt')
    assert 'new file' in newdiff['diff'] and '+brand new r34' in newdiff['diff'], newdiff
    req('GET', '/workspace/diff?path=../outside', expect=400)
    return 'library+panel+git'


def t_terminals():
    snap = post('/terminals', {'cols': 90, 'rows': 24}, expect=(200, 201))
    tid = snap['id']
    assert snap.get('cwd') and snap.get('shell'), snap
    time.sleep(0.4)
    post(f'/terminals/{tid}/input', {'text': 'echo R34_TERM_API\r'})
    out = ''
    cursor = snap.get('cursor') or 0
    deadline = time.time() + 8
    while time.time() < deadline:
        s = get(f'/terminals/{tid}?since={cursor}')
        out += s.get('output') or ''
        cursor = s.get('cursor') or cursor
        if out.count('R34_TERM_API') >= 2:
            break
        time.sleep(0.05)
    assert out.count('R34_TERM_API') >= 2 and '\ufffd' not in out and '\x1b' not in out, repr(out[-300:])
    post(f'/terminals/{tid}/input', {'text': "printf '中文API\\n'\r"})
    time.sleep(0.5)
    s = get(f'/terminals/{tid}?since={cursor}')
    assert '中文API' in (s.get('output') or ''), s
    post(f'/terminals/{tid}/resize', {'cols': 120, 'rows': 30})
    assert get('/terminals')['terminals']
    delete(f'/terminals/{tid}')
    req('GET', f'/terminals/{tid}', expect=404)
    return tid


def t_web_console():
    root_req = urllib.request.Request(BASEURL + '/', headers={'X-Fish-Token': TOKEN})
    with urllib.request.urlopen(root_req, timeout=10) as resp:
        html = resp.read().decode('utf-8', errors='replace')
        status = resp.status
    assert status == 200 and '<' in html, status
    # Legacy API overview endpoint if present
    req('GET', '/overview', expect=200)
    return f'html {len(html)} bytes'


CHECKS = [
    ('overview_doctor', t_overview),
    ('sessions_chat', t_sessions_chat),
    ('stream_sse', t_stream_and_sse),
    ('agents_sections', t_agents_sections),
    ('workspaces', t_workspaces),
    ('agent_chat_binding', t_agent_chat_binding),
    ('cron_templates_logs_inbox', t_cron_templates_logs),
    ('skills_taps', t_skills),
    ('plugins', t_plugins),
    ('mcp', t_mcp),
    ('models_profiles_config', t_models_profiles_config),
    ('connections', t_connections),
    ('library_workspace_panel_git', t_library_panel),
    ('terminals', t_terminals),
    ('web_console', t_web_console),
]

if sys.platform == 'win32':
    # ConPTY terminals are intentionally unsupported on Windows.
    CHECKS = [(name, fn) for name, fn in CHECKS if name != 'terminals']

passed = 0
for name, fn in CHECKS:
    if check(name, fn):
        passed += 1
report = {'passed': passed, 'total': len(CHECKS), 'results': RESULTS, 'port': port,
          'home': str(HOME), 'work': str(WORK)}
pathlib.Path(tempfile.gettempdir(), 'fish_e2e_api.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'\nSUMMARY {passed}/{len(CHECKS)}')
try:
    proc.terminate()
    proc.wait(timeout=5)
except Exception:
    proc.kill()
sys.exit(0 if passed == len(CHECKS) else 1)
