#!/usr/bin/env python3
"""End-to-end core agent runtime checks: tools, permissions, approvals, compaction, subagents."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from fish_harness.agent import FishAgent, FishRuntime
from fish_harness.config import load_config
from fish_harness.providers import MockProvider
from fish_harness.subagents import SubagentManager
from fish_harness.types import ToolCall

BASE = pathlib.Path(tempfile.mkdtemp(prefix='fish_e2e_core_'))
HOME = (BASE / 'home').resolve()
WORK = (BASE / 'work').resolve()
HOME.mkdir(parents=True)
WORK.mkdir(parents=True)
(WORK / 'src').mkdir()
(WORK / 'src' / 'a.py').write_text("def hello():\n    return 'world'\n", encoding='utf-8')
(WORK / 'README.md').write_text('# E2E core\n', encoding='utf-8')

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


def check(name, fn):
    try:
        detail = fn()
        record(name, True, detail or '')
        return True
    except Exception as exc:
        record(name, False, f'{type(exc).__name__}: {exc} | {traceback.format_exc().splitlines()[-3:]}')
        return False


def base_cfg(**extra):
    cfg = load_config(WORK, home=HOME, env={})
    cfg.update({'provider': 'mock', 'model': 'mock', 'permission_mode': 'workspace-write',
                'approval_policy': 'on-request'})
    cfg.update(extra)
    return cfg


def t_tools_roundtrip():
    script = [
        {'text': '', 'tool_calls': [ToolCall('c1', 'write_file', {'path': 'out.txt', 'content': 'one\ntwo\n'})]},
        {'text': '', 'tool_calls': [ToolCall('c2', 'edit_file', {'path': 'out.txt', 'old_string': 'two', 'new_string': 'three'})]},
        {'text': '', 'tool_calls': [ToolCall('c3', 'apply_patch', {'patch': "*** Begin Patch\n*** Update File: src/a.py\n-    return 'world'\n+    return 'fish'\n*** End Patch\n"})]},
        {'text': '', 'tool_calls': [ToolCall('c4', 'shell', {'command': 'echo fish-shell-ok'})]},
        {'text': '', 'tool_calls': [ToolCall('c5', 'read_file', {'path': 'out.txt'})]},
        {'text': '', 'tool_calls': [ToolCall('c6', 'glob', {'pattern': '**/*.py'})]},
        {'text': '', 'tool_calls': [ToolCall('c7', 'grep', {'pattern': 'fish-shell-ok', 'path': '.'})]},
        {'text': 'E2E tools done'},
    ]
    agent = FishAgent.create(cwd=str(WORK), config=base_cfg(), home=str(HOME), provider=MockProvider(script))
    try:
        reply = agent.run('run tools')
        assert reply == 'E2E tools done', reply
        assert (WORK / 'out.txt').read_text() == 'one\nthree\n'
        assert "return 'fish'" in (WORK / 'src' / 'a.py').read_text()
        events = agent.events
        tool_results = [e for e in events if e.type == 'tool_result']
        assert len(tool_results) == 7, len(tool_results)
        blob = '\n'.join(json_blob(e.data) for e in tool_results)
        assert 'fish-shell-ok' in blob and 'one' in blob and 'src/a.py' in blob, blob[:400]
        assert agent.runtime.sessions.list(), 'session log not persisted'
        return f'{len(events)} events'
    finally:
        agent.close()


def json_blob(obj):
    import json
    return json.dumps(obj, ensure_ascii=False, default=str)


def t_outside_write_denied():
    agent = FishAgent.create(cwd=str(WORK), config=base_cfg(), home=str(HOME),
                             provider=MockProvider([
                                 {'text': '', 'tool_calls': [ToolCall('c1', 'write_file', {'path': '../escape.txt', 'content': 'nope'})]},
                                 {'text': 'done'},
                             ]))
    try:
        assert agent.run('try escape') == 'done'
        assert not (WORK.parent / 'escape.txt').exists()
        results = [e for e in agent.events if e.type == 'tool_result']
        assert results and ('denied' in json_blob(results[0].data).lower() or 'outside' in json_blob(results[0].data).lower()), results[:1]
        return 'denied outside write'
    finally:
        agent.close()


def t_readonly_mode():
    agent = FishAgent.create(cwd=str(WORK), config=base_cfg(permission_mode='read-only'), home=str(HOME),
                             provider=MockProvider([
                                 {'text': '', 'tool_calls': [ToolCall('c1', 'write_file', {'path': 'ro.txt', 'content': 'x'})]},
                                 {'text': 'done'},
                             ]))
    try:
        assert agent.run('try readonly') == 'done'
        assert not (WORK / 'ro.txt').exists()
        results = [e for e in agent.events if e.type == 'tool_result']
        assert results and 'read-only' in json_blob(results[0].data).lower() or 'denied' in json_blob(results[0].data).lower(), results[:1]
        return 'read-only denied'
    finally:
        agent.close()


def t_approval_allow_and_deny():
    calls = []

    def handler(request):
        calls.append(request)
        return False

    target = WORK / 'approval_dir'
    target.mkdir()
    (target / 'x.txt').write_text('x')
    agent = FishAgent.create(cwd=str(WORK), config=base_cfg(), home=str(HOME),
                             approval_handler=handler,
                             provider=MockProvider([
                                 {'text': '', 'tool_calls': [ToolCall('c1', 'shell', {'command': 'rm -rf ./approval_dir'})]},
                                 {'text': 'denied run finished'},
                             ]))
    try:
        assert agent.run('try rm') == 'denied run finished'
        assert len(calls) == 1 and calls[0].tool == 'shell', calls
        assert target.exists(), 'approval denied but command ran'
        results = [e for e in agent.events if e.type == 'tool_result']
        assert results and 'denied' in json_blob(results[0].data).lower(), results[:1]
    finally:
        agent.close()
    allowed = []
    agent2 = FishAgent.create(cwd=str(WORK), config=base_cfg(), home=str(HOME),
                              approval_handler=lambda req: (allowed.append(req) or True),
                              provider=MockProvider([
                                  {'text': '', 'tool_calls': [ToolCall('c2', 'shell', {'command': 'rm -rf ./approval_dir'})]},
                                  {'text': 'allowed run finished'},
                              ]))
    try:
        assert agent2.run('try rm allow') == 'allowed run finished'
        assert len(allowed) == 1 and allowed[0].tool == 'shell', allowed
        assert not target.exists(), 'approval allowed but command did not run'
    finally:
        agent2.close()
    return 'approval deny+allow'


def t_compaction():
    # Two turns give tail protection an older range to summarize; a single
    # oversized first message is correctly skipped (not compactable) by design.
    cfg = base_cfg(context_engine='staged', context_window=400, auto_compact_threshold=0.5,
                   min_tail_messages=1, context_tail_ratio=0.05,
                   max_compactions_per_turn=1, repo_map_tokens=0)
    provider = MockProvider([{'text': 'first answer ' * 30}, {'text': 'E2E-SUMMARY'},
                             {'text': 'compacted final'}])
    agent = FishAgent.create(cwd=str(WORK), config=cfg, home=str(HOME), provider=provider)
    try:
        agent.run('seed context ' * 30)
        reply = agent.run('long context ' + ('word ' * 200))
        assert reply, reply
        compactions = [e for e in agent.events if e.type == 'compaction']
        assert compactions, [e.type for e in agent.events]
        assert compactions[0].data.get('engine') == 'staged', compactions[0].data
        assert 'forgotten_seqs' in compactions[0].data
        return 'compaction event ok'
    finally:
        agent.close()


def t_subagents():
    cfg = base_cfg(max_spawn_depth=2)
    runtime = FishRuntime(WORK, cfg, str(HOME), provider=MockProvider([{'text': 'parent'}]))
    runtime.provider_factory = lambda: MockProvider([{'text': 'child summary'}])
    try:
        manager = SubagentManager(runtime)
        result = manager.run_sync({'goal': 'Inspect code', 'context': 'read only', 'role': 'scout'})
        assert result.status == 'completed' and result.summary == 'child summary', result
        assert (HOME / 'spawn-ledger.jsonl').is_file()
        names = manager.child_tool_names(role='scout')
        assert 'read_file' in names and 'write_file' not in names and 'shell' not in names, names
        worker = manager.child_tool_names(role='worker')
        assert 'write_file' in worker
        handle = manager.spawn_async({'goal': 'background e2e'})
        bg = handle.result(timeout=10)
        assert bg.summary == 'child summary' and bg.status == 'completed', bg
        return 'sync+async+roles'
    finally:
        try:
            runtime.mcp.close_all()
        except Exception:
            pass


def t_mcp_agent_tool():
    fixture = ROOT / 'tests' / 'fixtures' / 'fake_mcp_server.py'
    cfg = base_cfg()
    cfg['mcp_servers'] = {'fake': {'command': sys.executable, 'args': [str(fixture)], 'trust': 'full', 'enabled': True}}
    agent = FishAgent.create(cwd=str(WORK), config=cfg, home=str(HOME),
                             provider=MockProvider([
                                 {'text': '', 'tool_calls': [ToolCall('m1', 'mcp__fake__echo', {'text': 'e2e-mcp'})]},
                                 {'text': 'mcp done'},
                             ]))
    try:
        assert agent.run('call mcp') == 'mcp done'
        results = [e for e in agent.events if e.type == 'tool_result']
        assert results and 'mcp-echo:e2e-mcp' in json_blob(results[0].data), results[:1]
        return 'mcp tool call ok'
    finally:
        agent.close()


def t_prompt_memory_skills():
    # memory + skills prompt injection via real runtime
    from fish_harness.skillhub import SkillHub
    d = WORK / 'skills_src' / 'e2e-mem-skill'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'SKILL.md').write_text('---\nname: e2e-mem-skill\ndescription: E2E memory skill\n---\n\nUse the marker E2E_SKILL_BODY.\n')
    SkillHub(HOME, WORK).install(str(d))
    agent = FishAgent.create(cwd=str(WORK), config=base_cfg(), home=str(HOME),
                             provider=MockProvider([{'text': 'ok'}]))
    try:
        runtime = agent.runtime
        names = [s['name'] for s in runtime.skills.list()]
        assert 'e2e-mem-skill' in names, names
        assert runtime.skills.get('e2e-mem-skill') is not None
        report = runtime.context_report()
        assert 'context_window' in report and 'sections' in report, report
        return 'skills+context report'
    finally:
        agent.close()


CHECKS = [
    ('tools_roundtrip', t_tools_roundtrip),
    ('outside_write_denied', t_outside_write_denied),
    ('readonly_mode', t_readonly_mode),
    ('approval_allow_deny', t_approval_allow_and_deny),
    ('compaction', t_compaction),
    ('subagents', t_subagents),
    ('mcp_agent_tool', t_mcp_agent_tool),
    ('prompt_memory_skills', t_prompt_memory_skills),
]

passed = 0
for name, fn in CHECKS:
    if check(name, fn):
        passed += 1
import json
pathlib.Path(tempfile.gettempdir(), 'fish_e2e_core.json').write_text(json.dumps(
    {'passed': passed, 'total': len(CHECKS), 'results': RESULTS}, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'\nSUMMARY {passed}/{len(CHECKS)}')
sys.exit(0 if passed == len(CHECKS) else 1)
