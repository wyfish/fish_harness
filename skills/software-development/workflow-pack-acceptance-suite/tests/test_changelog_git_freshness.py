from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import time

PACK = Path(__file__).resolve().parents[2]
GRACE = 7 * 24 * 60 * 60


def _module():
    path = PACK / "scripts/changelog_freshness.py"
    spec = importlib.util.spec_from_file_location("changelog_freshness_git", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(root: Path, *args: str, date: float | None = None) -> str:
    env = dict(os.environ)
    if date is not None:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(date))
        env["GIT_AUTHOR_DATE"] = stamp
        env["GIT_COMMITTER_DATE"] = stamp
    proc = subprocess.run(
        ["git", "-C", str(root), *args], text=True, capture_output=True, env=env
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def _init_repo(root: Path, now: float) -> None:
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Freshness Test")
    _git(root, "config", "user.email", "freshness@example.invalid")
    (root / "CHANGELOG.md").write_text("# Changelog\n")
    (root / "src.py").write_text("value = 1\n")
    _git(root, "add", "CHANGELOG.md", "src.py")
    _git(root, "commit", "-m", "baseline", date=now - 10 * 86400)


def _freshness(root: Path, now: float) -> str:
    helper = _module()
    check = getattr(helper, "git_freshness", lambda *_args, **_kwargs: "UNAVAILABLE")
    return check(root, now=now)


def test_commit_after_source_change_is_current(tmp_path):
    now = 2_000_000_000.0
    root = tmp_path / "pack"
    _init_repo(root, now)
    (root / "src.py").write_text("value = 2\n")
    _git(root, "add", "src.py")
    _git(root, "commit", "-m", "source change", date=now - 2 * 86400)
    (root / "CHANGELOG.md").write_text("# Changelog\n\n- Source change.\n")
    _git(root, "add", "CHANGELOG.md")
    _git(root, "commit", "-m", "document source change", date=now - 86400)

    assert _freshness(root, now) == "CURRENT"


def test_source_commit_uses_grace_then_stale_despite_newer_changelog_mtime(tmp_path):
    now = 2_000_000_000.0
    root = tmp_path / "pack"
    _init_repo(root, now)
    (root / "src.py").write_text("value = 2\n")
    _git(root, "add", "src.py")
    _git(root, "commit", "-m", "recent source change", date=now - 2 * 86400)
    changelog = root / "CHANGELOG.md"
    os.utime(changelog, (now + 86400, now + 86400))

    assert _freshness(root, now) == "GRACE"
    assert _freshness(root, now + 8 * 86400) == "STALE"


def test_dirty_meaningful_source_is_stale_even_when_changelog_mtime_is_newer(tmp_path):
    now = 2_000_000_000.0
    root = tmp_path / "pack"
    _init_repo(root, now)
    (root / "src.py").write_text("value = 3\n")
    changelog = root / "CHANGELOG.md"
    os.utime(changelog, (now + 86400, now + 86400))

    assert _freshness(root, now) == "STALE"


def test_state_archive_and_generated_files_do_not_make_source_stale(tmp_path):
    now = 2_000_000_000.0
    root = tmp_path / "pack"
    _init_repo(root, now)
    for name in (".hermes/state/run.json", "archive/old.md", "src/__pycache__/module.pyc", ".pytest_cache/cache"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("transient\n")

    assert _freshness(root, now) == "CURRENT"
