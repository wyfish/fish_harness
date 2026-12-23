"""Compliance reporter must hash the candidate root, not the process cwd."""
from __future__ import annotations

import importlib.util
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPT_DIR = PACK / "workflow-shared-references/scripts"
ENFORCER_PATH = SCRIPT_DIR / "gate_enforcer.py"
COMPLIANCE_PATH = SCRIPT_DIR / "gate_compliance.py"


def _load(path: Path, name: str):
    import sys
    sys.path.insert(0, str(SCRIPT_DIR))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _reported(compliance, *args, **kwargs):
    try:
        report = compliance.report_compliance(*args, **kwargs)
    except (ValueError, TypeError) as exc:
        assert False, f'public compliance raised instead of reporting: {exc}'
    return report


def test_compliance_uses_project_root_for_candidate_binding(tmp_path: Path, monkeypatch) -> None:
    enforcer = _load(ENFORCER_PATH, "candidate_root_enforcer")
    compliance = _load(COMPLIANCE_PATH, "candidate_root_compliance")
    project = tmp_path / "project"
    state = project / ".hermes/state"
    state.mkdir(parents=True)
    observed = {}

    def fake_check(route, evidence_dir, candidate_root):
        observed["candidate_root"] = candidate_root
        return {"valid": False, "checks": {}, "errors": []}

    monkeypatch.setattr(compliance, "check_gates", fake_check)
    compliance.report_compliance("fast", state)
    assert observed["candidate_root"] == project.resolve()


def test_external_state_never_guesses_home_cwd(tmp_path, monkeypatch):
    import pytest
    compliance = _load(COMPLIANCE_PATH, "external_compliance")
    state = tmp_path / 'external'; state.mkdir()
    monkeypatch.chdir(tmp_path)
    calls = []
    def check(*args):
        calls.append(args)
        return dict(valid=False, checks={}, errors=[])
    monkeypatch.setattr(compliance, 'check_gates', check)
    with pytest.raises(ValueError, match='candidate_root'):
        compliance._execution_binding('full', state, None)
    report = _reported(compliance, 'full', state)
    assert not report['compliant']
    assert any('candidate_root' in error for error in report['errors'])
    assert calls == []


def test_explicit_external_root_and_lane_bind_before_execution(tmp_path, monkeypatch):
    import inspect
    import json
    import pytest
    compliance = _load(COMPLIANCE_PATH, "explicit_compliance")
    assert 'candidate_root' in inspect.signature(compliance.report_compliance).parameters
    root = tmp_path / 'candidate'; root.mkdir()
    state = tmp_path / 'external'; state.mkdir()
    plan = dict(candidate_root=str(root), state_dir=str(state), route='full', lane_id='fee')
    (state / 'plan.json').write_text(json.dumps(plan))
    calls = []
    def check(route, evidence, candidate):
        calls.append((route, evidence, candidate))
        return dict(valid=False, checks={}, errors=[])
    monkeypatch.setattr(compliance, 'check_gates', check)
    compliance.report_compliance('full', state, candidate_root=root, lane_id='fee')
    assert calls == [('full', state, root)]
    for key, value in [('candidate_root', str(tmp_path)), ('state_dir', str(root)),
                       ('route', 'lean'), ('lane_id', 'other')]:
        bad = dict(plan, **{key: value})
        (state / 'plan.json').write_text(json.dumps(bad))
        with pytest.raises(ValueError, match='binding'):
            compliance._execution_binding('full', state, root, 'fee')
        report = _reported(compliance, 'full', state, candidate_root=root, lane_id='fee')
        assert not report['compliant'] and report['errors']
    assert len(calls) == 1


def test_unsupported_root_is_rejected_without_gates(tmp_path, monkeypatch):
    import inspect
    import pytest
    compliance = _load(COMPLIANCE_PATH, "invalid_root_compliance")
    assert 'candidate_root' in inspect.signature(compliance.report_compliance).parameters
    state = tmp_path / 'state'; state.mkdir()
    file = tmp_path / 'file'; file.write_text('not a candidate directory')
    calls = []
    monkeypatch.setattr(compliance, 'check_gates', lambda *args: calls.append(args))
    for root in [file, tmp_path / 'missing', Path('relative')]:
        with pytest.raises(ValueError, match='candidate_root'):
            compliance._execution_binding('full', state, root)
        report = _reported(compliance, 'full', state, candidate_root=root)
        assert not report['compliant'] and report['checks'].get('binding') == 'FAIL'
    assert calls == []

def test_empty_and_unknown_bindings_are_structured_without_runner(tmp_path, monkeypatch):
    compliance = _load(COMPLIANCE_PATH, "blocked_compliance")
    state = tmp_path / '.hermes/state'; state.mkdir(parents=True)
    calls = []
    monkeypatch.setattr(compliance, 'check_gates', lambda *a: calls.append(a))
    for route, root in [('full', ''), ('unknown', tmp_path), ('full', 'relative')]:
        report = _reported(compliance, route, state, candidate_root=root)
        assert report['compliant'] is False
        assert report['errors'] and report['checks'].get('binding') == 'FAIL'
    assert calls == []


def test_binding_cli_json_fails_without_traceback(tmp_path):
    import json
    import subprocess
    import sys
    state = tmp_path / 'external'; state.mkdir()
    result = subprocess.run([sys.executable, '-B', str(COMPLIANCE_PATH), '--route', 'full',
                             '--evidence', str(state), '--candidate-root', '', '--json', '--ci'],
                            capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode != 0
    assert result.stdout.lstrip().startswith('{'), result.stderr
    report = json.loads(result.stdout)
    assert report['compliant'] is False and report['errors']
    assert 'Traceback' not in result.stderr


def test_native_outputs_binding_error_is_structured(tmp_path, monkeypatch, capsys):
    import json
    import sys
    enforcer = _load(ENFORCER_PATH, 'blocked_native_outputs')
    state = tmp_path / 'external'; state.mkdir()
    calls = []
    monkeypatch.setattr(enforcer, 'check_gates', lambda *a, **kw: calls.append(a))
    monkeypatch.setattr(sys, 'argv', [str(ENFORCER_PATH), '--route', 'full', '--state-dir',
                                    str(state), '--candidate-root', '', '--outputs', str(state), '--json'])
    import pytest
    with pytest.raises(SystemExit) as exit:
        enforcer.main()
    assert exit.value.code == 1
    report = json.loads(capsys.readouterr().out)
    assert report['valid'] is False and report['checks'].get('binding') == 'FAIL'
    assert calls == []


def _inventory_fixture(tmp_path):
    import shutil
    module = _load(PACK / 'workflow-pack-acceptance-suite/tests/test_pack_consistency_phase2.py',
                   'inventory_fixture_module')
    owner = _load(PACK / 'scripts/check-inventory-counts.py', 'inventory_fixture_owner')
    for path in owner.skill_manifests(PACK):
        target = tmp_path / path.relative_to(PACK)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for relative in ['pack-support.yaml', 'workflow-shared-references/capability-matrix.json',
                     'workflow-shared-references/references/skill-index.md', 'README.md', 'README.zh-CN.md']:
        target = tmp_path / relative; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PACK / relative, target)
    module.PACK = tmp_path
    return module


def test_inventory_ignores_only_workflow_archive(tmp_path):
    module = _inventory_fixture(tmp_path)
    archive = tmp_path / '.hermes/archive/prior/candidate/SKILL.md'
    archive.parent.mkdir(parents=True)
    archive.write_text('---\nversion: 0.0.0\n---\n')
    module.test_canonical_version_sources_are_uniform()


def test_inventory_keeps_unexpected_current_and_other_hidden_manifests(tmp_path):
    import pytest
    module = _inventory_fixture(tmp_path)
    for relative in ['unexpected/SKILL.md', '.other/SKILL.md']:
        path = tmp_path / relative; path.parent.mkdir(parents=True)
        path.write_text((tmp_path / 'SKILL.md').read_text())
        with pytest.raises(AssertionError, match='found 68'):
            module.test_canonical_version_sources_are_uniform()
        path.unlink()

def test_malformed_canonical_state_is_structured_without_runner(tmp_path, monkeypatch):
    compliance = _load(COMPLIANCE_PATH, 'malformed_canonical_compliance')
    state = tmp_path / '.hermes/state'; state.mkdir(parents=True)
    calls = []
    monkeypatch.setattr(compliance, 'check_gates', lambda *a: calls.append(a))
    for name, content in [('context.yaml', 'route: full\nmode normal\n'),
                          ('plan.json', '{'), ('verification.json', '[]')]:
        path = state / name; path.write_text(content)
        report = _reported(compliance, 'full', state)
        assert report['compliant'] is False and report['checks'].get('binding') == 'FAIL'
        assert any(name in error for error in report['errors'])
        path.unlink()
    assert calls == []
