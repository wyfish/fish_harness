"""Regression test: the pack hook must not leak git plumbing env into the audit."""
from __future__ import annotations

import subprocess
from pathlib import Path


PACK = Path(__file__).resolve().parents[2]
HOOK = PACK / "scripts/pre-commit-hook.sh"



def test_hook_preserves_actual_index_and_only_checks_completed_audit() -> None:
    """Hook consumes the real staged tree, never reruns nested git tests."""
    body = HOOK.read_text()
    assert 'unset GIT_DIR' not in body
    assert 'bash "$ROOT/scripts/run-pack-audit.sh" --check' in body
    assert '"$ROOT/scripts/run-pack-audit.sh";' not in body


def test_inherited_index_file_does_not_break_self_contained_git_tests(tmp_path: Path) -> None:
    """带一个无效 GIT_INDEX_FILE 时，先清洗再跑 git 的序列必须成功。"""
    repo = tmp_path / "repo"
    repo.mkdir()
    script = (
        "unset GIT_DIR GIT_INDEX_FILE GIT_WORK_TREE GIT_OBJECT_DIRECTORY "
        "GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_COMMON_DIR GIT_PREFIX; "
        "git init -q -b main && git add a.txt && "
        "git -c user.name=T -c user.email=t@example.invalid commit -qm base"
    )
    (repo / "a.txt").write_text("x\n")
    env = {"PATH": "/opt/homebrew/bin:/usr/bin:/bin", "HOME": str(tmp_path),
           "GIT_INDEX_FILE": str(PACK / ".git/index")}
    result = subprocess.run(["bash", "-c", script], cwd=repo, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (repo / ".git/HEAD").is_file()


def test_hook_dispatches_check_only_and_preserves_alternate_index(tmp_path):
    import os
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    scripts = tmp_path / 'scripts'; scripts.mkdir()
    (scripts / 'tool-guard.py').write_text('raise SystemExit(0)\n')  # explicit authorization seam
    audit = scripts / 'run-pack-audit.sh'
    audit.write_text('#!/bin/sh\n[ "$1" = "--check" ] && [ "$GIT_INDEX_FILE" = "$EXPECTED_INDEX" ]\n')
    audit.chmod(0o755)
    index = str(tmp_path / 'alternate-index')
    result = subprocess.run(['/bin/bash', str(HOOK)], cwd=tmp_path,
                            env=dict(os.environ, GIT_INDEX_FILE=index, EXPECTED_INDEX=index),
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'no tests rerun' in result.stdout
