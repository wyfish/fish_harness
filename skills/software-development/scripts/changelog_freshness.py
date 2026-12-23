"""Report CHANGELOG freshness using Git history; mtimes are advisory only."""
import os
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

GRACE_SECONDS = 7 * 24 * 60 * 60
IGNORED_DIRS = {".git", ".hermes", ".state", ".cache", ".pytest_cache", "__pycache__", ".venv", "venv", "node_modules", "archive", "dist", "build", "coverage"}


def _meaningful_path(name):
    path = PurePosixPath(name)
    return not any(part in IGNORED_DIRS for part in path.parts)


def _git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def _commit_fields(output):
    fields = output.strip().split("\0")
    if len(fields) != 2 or not fields[0]:
        return None
    try:
        return fields[0], int(fields[1])
    except ValueError:
        return None


def git_freshness(root, now=None):
    """Classify freshness from Git ancestry and meaningful working-tree changes."""
    root = Path(root).resolve()
    now = time.time() if now is None else now
    top = _git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root:
        return "UNKNOWN"

    status = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames", "--", ".")
    if status.returncode != 0:
        return "UNKNOWN"
    for record in status.stdout.split("\0"):
        if not record:
            continue
        relative = record[3:] if len(record) >= 3 else ""
        if _meaningful_path(relative):
            return "STALE"

    changelog = _git(root, "log", "-1", "--format=%H%x00%ct", "HEAD", "--", "CHANGELOG.md")
    tracked = _git(root, "ls-files", "-z")
    if changelog.returncode != 0 or tracked.returncode != 0:
        return "UNKNOWN"
    changelog_commit = _commit_fields(changelog.stdout)
    tracked_paths = [
        os.fsdecode(path) for path in tracked.stdout.encode("utf-8", "surrogateescape").split(b"\0") if path
    ]
    # A deleted CHANGELOG.md cannot be "current": Git would still report the last
    # commit that touched it, which previously produced a confident CURRENT.
    if "CHANGELOG.md" not in tracked_paths or not (root / "CHANGELOG.md").is_file():
        return "UNKNOWN"
    source_paths = [
        os.fsdecode(path) for path in tracked.stdout.encode("utf-8", "surrogateescape").split(b"\0")
        if path and os.fsdecode(path) != "CHANGELOG.md" and _meaningful_path(os.fsdecode(path))
    ]
    if changelog_commit is None or not source_paths:
        return "UNKNOWN"
    if sum(len(path.encode("utf-8", "surrogateescape")) + 1 for path in source_paths) > 180_000:
        return "UNKNOWN"
    source = _git(root, "log", "-1", "--format=%H%x00%ct", "HEAD", "--", *source_paths)
    if source.returncode != 0:
        return "UNKNOWN"
    source_commit = _commit_fields(source.stdout)
    if source_commit is None:
        return "UNKNOWN"

    ancestry = _git(root, "merge-base", "--is-ancestor", source_commit[0], changelog_commit[0])
    if ancestry.returncode == 0:
        return "CURRENT"
    if ancestry.returncode != 1:
        return "UNKNOWN"
    age = now - source_commit[1]
    if age < 0:
        return "UNKNOWN"
    if age <= GRACE_SECONDS:
        return "GRACE"
    return "STALE"


def latest_pack_mtime(root):
    """Retained for diagnostics/tests; CLI freshness does not trust mtimes."""
    root = Path(root)
    latest = 0.0
    for directory, names, files in os.walk(root):
        names[:] = [name for name in names if name not in IGNORED_DIRS]
        for name in files:
            path = Path(directory) / name
            if path == root / "CHANGELOG.md":
                continue
            try:
                latest = max(latest, path.stat().st_mtime)
            except OSError:
                continue
    return latest


def freshness_state(changelog_mtime, latest_mtime, now):
    """Legacy mtime classifier retained only for existing focused scope tests."""
    if latest_mtime <= 0 or changelog_mtime <= 0:
        return "UNKNOWN"
    if changelog_mtime >= latest_mtime:
        return "CURRENT"
    if now - latest_mtime <= GRACE_SECONDS:
        return "GRACE"
    return "STALE"


def main(root):
    root = Path(root).resolve()
    state = git_freshness(root)
    if state == "CURRENT":
        print("CHANGELOG: current according to Git history and clean meaningful source tree")
    elif state == "GRACE":
        print("CHANGELOG: update window — Git records a recent source change not yet covered by CHANGELOG (7-day grace)")
    elif state == "STALE":
        print("ADVISORY: CHANGELOG is stale by Git history or meaningful working-tree changes; filesystem mtime cannot refresh it")
    else:
        print("CHANGELOG freshness UNKNOWN: Git history or source inventory unavailable")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: changelog_freshness.py PACK_ROOT")
    raise SystemExit(main(sys.argv[1]))
