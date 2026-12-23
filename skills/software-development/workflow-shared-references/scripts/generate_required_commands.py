#!/usr/bin/env python3
"""Project selected-stage commands; generation never executes or passes gates."""
from __future__ import annotations

import argparse
import json
import shlex
import sys

from route_contracts import load_route_contracts, resolve_mode_contract

# Bind named evidence checks to artifacts, not to a second route/gate policy.
CHECK_ARTIFACTS = {
    "tdd": "plan.json",
    "incident_response": "incident-brief.md",
    "llm_evaluation": "evaluations/",
    "safety_gate": "safety-gate.md|safety-gate.json",
    "data_quality": "data-quality.md|data-quality.json|release-packet.json",
}


def project(route, stage, mode, state_dir, candidate_root, task):
    manifest = load_route_contracts()
    contract = resolve_mode_contract(route, mode, stage, manifest)
    artifacts = contract['stage_artifacts'][stage]
    selected = {}
    for gate in contract['gates']:
        checks = contract['gate_checks'][gate]
        if stage != 'exit':
            checks = [check for check in checks if stage != 'classification' and
                      (check.removeprefix('artifact:') if check.startswith('artifact:')
                       else CHECK_ARTIFACTS.get(check)) in artifacts]
        if checks:
            selected[gate] = checks

    commands = []
    unresolved = []

    def add(argv):
        commands.append(shlex.join(argv))

    for key, value in [('state_dir', state_dir), ('candidate_root', candidate_root), ('task', task)]:
        if value is None:
            unresolved.append(key)
    state_dir = state_dir if state_dir is not None else '<state-dir>'
    candidate_root = candidate_root if candidate_root is not None else '<candidate-root>'
    task = task if task is not None else '<task>'
    python = ['python3.11', '-B']
    if stage == 'exit' and route == 'full':
        add(python + ['workflow-shared-references/scripts/gate_enforcer.py', '--route', route,
                      '--state-dir', state_dir, '--candidate-root', candidate_root,
                      '--outputs', state_dir, '--verifier-id', '<actual-verifier-id>', '--json'])
        unresolved.append('verifier_id')
    else:
        add(python + ['workflow-shared-references/scripts/lane_contract_validator.py', '--lane', route,
                      '--stage', stage, '--mode', mode, '--state-dir', state_dir,
                      '--candidate-root', candidate_root, '--json'])
    if stage in {'classification', 'implementation'}:
        guard = python + ['scripts/tool-guard.py']
        binding = ['--route', route, '--task', task, '--cwd', candidate_root]
        add(guard + ['engage'] + binding)
        add(guard + ['record'] + binding + ['--router-nonce', '<returned-router-nonce>'])
        unresolved.append('router_nonce')
    if route == 'fast' and stage in {'classification', 'implementation'}:
        add(python + ['fast-path-execution/scripts/permission_enforcer.py', '--mode', mode,
                      '--from-json', '<eligibility.json>'])
        unresolved.append('eligibility_json')
    if stage == 'implementation' or route == 'fast':
        commands.append('<targeted-validation>')
        unresolved.append('targeted_validation')
    # Evidence and reviews require actual dispatch, not invented executables.
    dispatch = [{'gate': gate, 'checks': checks, 'status': 'UNRESOLVED',
                 'action': 'controller dispatch and bind actual evidence'}
                for gate, checks in selected.items()]
    if dispatch:
        unresolved.append('selected_gate_evidence')
    return {'route': route, 'stage': stage, 'mode': mode,
            'canon_source': 'workflow-shared-references/references/route-contracts.json',
            'selected_gates': list(selected), 'selected_checks': selected,
            'required_artifacts': artifacts, 'mode_obligations': contract['obligations'],
            'commands': commands, 'controller_dispatch': dispatch,
            'unresolved': unresolved, 'verdict': 'GENERATED', 'execution_status': 'NOT_EXECUTED'}


def main():
    manifest = load_route_contracts()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--route', required=True, choices=list(manifest['routes']))
    ap.add_argument('--stage', default='classification', choices=manifest['stages'])
    ap.add_argument('--mode', choices=list(manifest['modes']))
    ap.add_argument('--state-dir')
    ap.add_argument('--candidate-root')
    ap.add_argument('--task')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()
    mode = args.mode if args.mode is not None else ('normal' if args.route == 'fast' else 'standard')
    try:
        result = project(args.route, args.stage, mode, args.state_dir, args.candidate_root, args.task)
    except ValueError as exc:
        ap.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print('GENERATED / NOT_EXECUTED')
        print('\n'.join(result['commands']))
        print('Controller dispatch: ' + json.dumps(result['controller_dispatch'], ensure_ascii=False))
        print('Unresolved: ' + ', '.join(result['unresolved']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
