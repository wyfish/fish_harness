"""Git repository sources for skills and plugins (offline-friendly, shallow clone)."""
from __future__ import annotations

import pathlib
import shutil
import subprocess


_GIT_HOSTS = (
    "github.com", "gitlab.com", "gitee.com", "bitbucket.org",
    "codeberg.org", "git.sr.ht",
)


def is_git_source(source: str) -> bool:
    """Return True when ``source`` should be cloned with git rather than fetched as a file."""
    raw = str(source or "").strip()
    if not raw:
        return False
    # Existing local paths keep their filesystem semantics.
    try:
        if pathlib.Path(raw).expanduser().exists():
            return False
    except OSError:
        pass
    if raw.startswith(("git+", "git@", "file://")):
        return True
    base = raw.split("#", 1)[0].rstrip("/")
    if base.endswith(".git"):
        return True
    if "://" in base:
        scheme, rest = base.split("://", 1)
        if scheme in ("http", "https", "ssh", "git"):
            host = rest.split("/", 1)[0].lower()
            path_parts = [part for part in rest.split("/")[1:] if part]
            if host in _GIT_HOSTS and len(path_parts) >= 2:
                return True
    return False


def clone_git_source(source: str, dest: pathlib.Path, timeout: int = 180) -> pathlib.Path:
    """Shallow-clone a git source into ``dest`` and drop .git metadata.

    Supports ``git+<url>``, ``<url>#<ref>``, ``git@host:owner/repo.git`` and
    ``https://host/owner/repo(.git)``. Raises ValueError with a concise stderr tail.
    """
    raw = str(source or "").strip()
    if raw.startswith("git+"):
        raw = raw[4:]
    ref = None
    if "#" in raw:
        raw, ref = raw.split("#", 1)
        ref = ref.strip() or None
    raw = raw.strip()
    if not raw or raw.startswith("-"):
        raise ValueError(f"invalid git source: {source!r}")
    if not (raw.startswith(("https://", "http://", "ssh://", "git://", "git@", "file://"))):
        raise ValueError(f"unsupported git url: {source!r}")
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    from .platform_utils import remove_tree

    def _cleanup(target):
        try:
            remove_tree(target)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass

    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", "--", raw, str(dest)],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise ValueError("git executable not found") from exc
    except subprocess.TimeoutExpired as exc:
        _cleanup(dest)
        raise ValueError(f"git clone timed out after {timeout}s") from exc
    if proc.returncode != 0:
        _cleanup(dest)
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ValueError(f"git clone failed: {detail[-1] if detail else proc.returncode}")
    if ref:
        try:
            fetch = subprocess.run(
                ["git", "-C", str(dest), "fetch", "--depth", "1", "origin", ref],
                capture_output=True, text=True, timeout=timeout,
            )
            if fetch.returncode != 0:
                detail = (fetch.stderr or fetch.stdout or "").strip().splitlines()
                raise ValueError(f"git fetch {ref} failed: {detail[-1] if detail else fetch.returncode}")
            checkout = subprocess.run(
                ["git", "-C", str(dest), "checkout", "--detach", "FETCH_HEAD"],
                capture_output=True, text=True, timeout=timeout,
            )
            if checkout.returncode != 0:
                detail = (checkout.stderr or checkout.stdout or "").strip().splitlines()
                raise ValueError(f"git checkout {ref} failed: {detail[-1] if detail else checkout.returncode}")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            _cleanup(dest)
            raise
    _cleanup(dest / ".git")
    return dest
