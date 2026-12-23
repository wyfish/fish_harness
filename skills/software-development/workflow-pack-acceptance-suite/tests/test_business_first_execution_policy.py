"""Business-first prose projections retain canonical gates and fail-closed semantics."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACK / 'workflow-shared-references/scripts'))
import lane_contract_validator as lane

spec = importlib.util.spec_from_file_location(
    'business_first_permission', PACK / 'fast-path-execution/scripts/permission_enforcer.py')
assert spec is not None and spec.loader is not None
permission = importlib.util.module_from_spec(spec)
spec.loader.exec_module(permission)


def text(name):
    return (PACK / name).read_text()


def section(document, heading):
    match = re.search(r'^' + re.escape(heading) + r'\n(.*?)(?=^## |\Z)', document,
                      re.MULTILINE | re.DOTALL)
    assert match, f'Missing policy section: {heading}'
    return match.group(1)


def test_lean_slim_projection_matches_root_and_machine_contract():
    contract = json.loads(text('workflow-shared-references/references/route-contracts.json'))['routes']['lean']
    assert contract['slim_allowed'] is False
    assert contract['independent_review_count'] == 1
    assert contract['verification_level'] == 'L2'
    assert 'parent-script' in contract['verification_modes_allowed']
    assert 'forbidden for full/lean/hotfix/ai_release' in text('SKILL.md')
    flow = section(text('lean-disciplined-execution/SKILL.md'), '## Required Flow')
    assert re.search(r'Slim.*(?:does not apply|is forbidden).*lean', flow, re.IGNORECASE)
    assert not re.search(r'no\s+longer\s+commit blockers|steps 5[–-]7.*(?:optional|not required)', flow, re.DOTALL)
    assert 'one independent review packet' in flow and 'parent-script' in flow and 'L2' in flow
    assert 'gate_enforcer' in flow


@pytest.mark.parametrize('name,heading', [
    ('claw-inspired-operator/SKILL.md', '## Business Outcome First'),
    ('engineering-workflow-router/SKILL.md', '### Outcome and Risk Basis'),
])
def test_outcome_policy_links_risk_evidence_and_lawful_stop(name, heading):
    policy = section(text(name), heading)
    # Relations matter: not just isolated outcome/risk/evidence/stop keywords.
    assert re.search(r'business outcome.*actual failure impact', policy, re.DOTALL)
    assert re.search(r'minimum sufficient evidence.*(?:acceptance|outcome)', policy, re.DOTALL)
    assert re.search(r'stop or rollback.*(?:unsafe|permission|drift)', policy, re.DOTALL)
    assert re.search(r'sufficient.*(?:lawful exit|registered gates)', policy, re.DOTALL)
    assert re.search(r'unknown.*(?:not|never).*safe', policy, re.IGNORECASE | re.DOTALL)
    assert 'new report fields' in policy
    assert not re.search(r'(?:skip|waive|bypass) (?:required|registered) gates', policy)


def test_tool_use_and_evidence_reuse_preserve_controller_obligations():
    controller = text('claw-inspired-operator/SKILL.md')
    policy = section(controller, '## Business Outcome First')
    assert re.search(r'modifying a tool.*using a validated tool', policy, re.DOTALL)
    assert re.search(r'using a validated tool.*target.*permissions', policy, re.DOTALL)
    assert re.search(r'\.md.*(?:not|never).*safe', policy, re.DOTALL)
    assert re.search(r'phase change alone.*not.*repeat', policy, re.DOTALL)
    assert 'stage checks' in policy and 'drift' in policy and 'freshness' in policy
    assert 'required lean/full independence' in policy
    assert 'no useful independent judgment or isolation/parallel benefit' in policy
    # Existing native stage/exit and independent-review rules are retained, not replaced.
    assert '--stage implementation' in controller and '--stage release' in controller
    assert 'gate_enforcer.py --outputs' in controller
    assert 'Lean needs one reviewer packet' in controller
    assert 'Full needs `design-spec`' in controller


@pytest.mark.parametrize('risk', [None, False, 'true'])
def test_unknown_or_unsafe_tool_target_cannot_auto_pass(risk):
    checks = {key: True for key in permission.CHECKS}
    checks['low_risk'] = risk
    for mode in ('normal', 'ultra'):
        _, failures = permission.evaluate(checks, mode)
        assert any(item['check'] == 'low_risk' for item in failures)


def test_small_markdown_copy_is_not_semantic_permission(tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    subprocess.run(['git', '-C', str(tmp_path), '-c', 'user.name=Tests',
                    '-c', 'user.email=tests@example.invalid', 'commit', '--allow-empty',
                    '-qm', 'fixture'], check=True)
    (tmp_path / 'reference.md').write_text('Agent instructions can change behavior.\n')
    inferred = permission.auto_infer(tmp_path)
    assert inferred['local_scope'] is True
    assert inferred['low_risk'] is None
    assert permission.evaluate(inferred, 'normal')[1]
    unknown = {'status': 'UNKNOWN', 'files': 0, 'lines': 0, 'files_list': []}
    assert not lane.validate_lane('lean', tmp_path, unknown)['valid']
    assert not lane.validate_lane('fast', tmp_path, unknown)['valid']
