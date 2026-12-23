"""Regression tests for dual-review's run-automated-checks.sh.

The script historically used `declare -A` (bash 4+) and a `ROOT="${1:-.}"`
parameter capture that swallowed `--json`, breaking it on macOS bash 3.2.
These tests lock in bash-3.2 compatibility and correct flag parsing.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
SCRIPT = PACK / "dual-review/scripts/run-automated-checks.sh"


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=PACK,
        text=True,
        capture_output=True,
        check=False,
    )


def test_script_is_bash3_syntax_clean() -> None:
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        cwd=PACK,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_json_mode_parses_without_root_arg() -> None:
    # `--json` must be parsed as a flag, not captured as ROOT (the historical bug).
    result = _run("--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert "status" in data
    assert "results" in data
    assert set(data["results"]) == {"lint", "typecheck", "secrets", "deps", "syntax"}


def test_no_declare_A_in_script() -> None:
    # `declare -A` requires bash 4+; macOS ships bash 3.2.
    content = SCRIPT.read_text()
    assert "declare -A" not in content


def test_focused_tools_share_comma_paths_and_report_execution_errors(tmp_path):
    import os
    import sys
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    log = tmp_path / 'argv.jsonl'
    for name in ('ruff', 'mypy', 'rg'):
        tool = bindir / name
        tool.write_text(
            f'#!{sys.executable}\nimport json, os, sys\n'
            'with open(os.environ["PROBE_LOG"], "a") as stream: stream.write(json.dumps(sys.argv) + "\\n")\n'
            'print("retained tool diagnostic", file=sys.stderr)\n'
            + ('sys.exit(int(os.environ["RG_EXIT"]))\n' if name == 'rg' else 'sys.exit(0)\n'))
        tool.chmod(0o755)
    (bindir / 'python3').symlink_to(sys.executable)
    for name in ('a.py', 'b.py'):
        (tmp_path / name).write_text('VALUE = 1\n')
    env = dict(os.environ, PATH=f'{bindir}:/usr/bin:/bin', PROBE_LOG=str(log))
    for code, status in ((1, 'PASS'), (2, 'FAIL')):
        result = subprocess.run(['/bin/bash', str(SCRIPT), '--root', str(tmp_path),
                                 '--files', 'a.py,b.py', '--json'], env=dict(env, RG_EXIT=str(code)),
                                text=True, capture_output=True)
        data = json.loads(result.stdout)
        assert data['results']['secrets'] == status
        assert result.returncode == (0 if code == 1 else 1)
        assert 'retained tool diagnostic' in result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert all(call[-2:] == ['a.py', 'b.py'] for call in calls)


def test_files_mode_runs_syntax_check() -> None:
    focus = "workflow-shared-references/scripts/gate_enforcer.py,workflow-shared-references/scripts/route_contracts.py"
    result = _run("--files", focus)
    # exit 0 when no hard failure; secret/lint NOT_RUN are non-fatal
    assert result.returncode == 0, result.stderr
    assert "syntax:" in result.stdout
    assert "PASS" in result.stdout
