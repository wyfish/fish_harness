"""Small cross-platform helpers: advisory file locks and shell argv.

The harness runs on macOS, Linux and Windows. ``fcntl``/``pty``/``termios`` are
POSIX-only, so importing them at module top level breaks the desktop backend on
Windows. These helpers keep the platform branching in one place.
"""
from __future__ import annotations

import contextlib
import importlib
import os
import pathlib

try:  # pragma: no cover - POSIX
    _fcntl = importlib.import_module("fcntl")
except ImportError:  # pragma: no cover - Windows
    _fcntl = None

_msvcrt = None
if os.name == "nt":  # pragma: no cover - Windows only
    try:
        _msvcrt = importlib.import_module("msvcrt")
    except ImportError:
        _msvcrt = None


def is_windows(platform_name: str | None = None) -> bool:
    name = str(platform_name if platform_name is not None else os.name).lower()
    return name in ("nt", "windows", "win32")


def configure_sqlite(conn, busy_timeout_ms: int = 5000) -> None:
    """Enable WAL + busy timeout so concurrent processes do not hit 'locked'."""
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
        pass


def pid_alive(pid, *, platform_name: str | None = None, os_name: str | None = None) -> bool:
    """Cross-platform liveness probe for a PID.

    On Windows ``os.kill(pid, 0)`` calls ``TerminateProcess`` and KILLS the
    target, so use ``OpenProcess``/``GetExitCodeProcess`` there instead.
    """
    try:
        value = int(pid)
    except (TypeError, ValueError):
        return False
    if value <= 0:
        return False
    effective_os = os_name if os_name is not None else ("nt" if is_windows(platform_name) else os.name)
    if str(effective_os).lower() == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, value)
            if not handle:
                # Access denied (5) means the process exists but is protected.
                return int(ctypes.get_last_error()) == 5
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return int(code.value) == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            return False
    try:
        os.kill(value, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def remove_tree(path, attempts: int = 6, delay: float = 0.15) -> None:
    """Remove a directory tree, retrying transient locks and clearing read-only bits."""
    import gc
    import shutil
    import stat
    import time

    def _on_error(func, target, exc_info):
        try:
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
            func(target)
            return
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass
        raise exc_info[1] if isinstance(exc_info, tuple) else exc_info

    last: Exception | None = None
    for attempt in range(max(1, attempts)):
        try:
            shutil.rmtree(path, onerror=_on_error)
            return
        except FileNotFoundError:
            return
        except (PermissionError, OSError) as exc:
            last = exc
            gc.collect()
            time.sleep(delay * (attempt + 1))
    if last is not None:
        raise last


@contextlib.contextmanager
def file_lock(path, blocking: bool = True):
    """Advisory machine-wide lock on a sidecar file.

    Yields ``True`` when the lock was acquired. Falls back to an unlocked,
    in-process-only mode when neither ``fcntl`` nor ``msvcrt`` is available.
    """
    lock_path = pathlib.Path(path)
    fd = None
    locked = False
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        yield False
        return
    try:
        if _fcntl is not None:
            flags = _fcntl.LOCK_EX | (0 if blocking else _fcntl.LOCK_NB)
            try:
                _fcntl.flock(fd, flags)
                locked = True
            except OSError:
                locked = False
        elif _msvcrt is not None:
            try:
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                getattr(_msvcrt, "locking")(
                    fd, getattr(_msvcrt, "LK_LOCK" if blocking else "LK_NBLCK"), 1)
                locked = True
            except OSError:
                locked = False
        else:
            locked = True
        yield locked
    finally:
        if locked:
            try:
                if _fcntl is not None:
                    _fcntl.flock(fd, _fcntl.LOCK_UN)
                elif _msvcrt is not None:
                    os.lseek(fd, 0, os.SEEK_SET)
                    getattr(_msvcrt, "locking")(fd, getattr(_msvcrt, "LK_UNLCK"), 1)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass


def shell_argv(command: str, platform_name: str | None = None) -> list[str]:
    """Return an argv that runs ``command`` through the platform shell."""
    if is_windows(platform_name):
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        return [comspec, "/d", "/s", "/c", str(command)]
    return ["/bin/sh", "-c", str(command)]


def run_shell(command: str, **kwargs):
    """Run a shell command string; uses ``shell=True`` on Windows so embedded
    quotes survive (list-argv via cmd.exe gets mangled by list2cmdline)."""
    import subprocess

    if is_windows():
        return subprocess.run(str(command), shell=True, **kwargs)
    return subprocess.run(["/bin/sh", "-c", str(command)], **kwargs)


def rotate_jsonl(path, max_bytes: int, backup_count: int = 1) -> bool:
    """Rotate an append-only JSONL log when it exceeds ``max_bytes``.

    Keeps up to ``backup_count`` generation files (``<name>.1``, ``<name>.2``).
    Returns True when a rotation happened.  Best-effort; never raises.
    """
    import pathlib as _pathlib

    if max_bytes <= 0:
        return False
    target = _pathlib.Path(path)
    try:
        if not target.is_file() or target.stat().st_size <= max_bytes:
            return False
    except OSError:
        return False
    try:
        for index in range(max(1, int(backup_count)), 0, -1):
            older = target.with_name(target.name + f".{index}")
            if index == max(1, int(backup_count)):
                if older.exists():
                    try:
                        older.unlink()
                    except OSError:
                        pass
            else:
                nxt = target.with_name(target.name + f".{index + 1}")
                if older.exists():
                    try:
                        os.replace(older, nxt)
                    except OSError:
                        pass
        os.replace(target, target.with_name(target.name + ".1"))
        return True
    except OSError:
        return False


def default_shell(platform_name: str | None = None) -> str:
    """Best available interactive shell path for the current platform."""
    if is_windows(platform_name):
        return os.environ.get("COMSPEC") or "cmd.exe"
    for candidate in ("/bin/zsh", "/bin/bash", "/bin/sh"):
        if pathlib.Path(candidate).exists():
            return candidate
    return "/bin/sh"
