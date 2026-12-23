"""Persistent PTY terminal sessions for the desktop workspace panel.

Pure stdlib: ``pty.openpty`` + ``subprocess.Popen`` + a reader thread per
session. Output is kept in a bounded buffer and served incrementally so the
SwiftUI panel can poll for new bytes without losing scrollback.
"""
from __future__ import annotations

import codecs
import os
import pathlib
import signal
import struct
import subprocess
import threading
import time
import uuid

from .platform_utils import default_shell, is_windows

try:  # POSIX only: Windows has no pty/termios/fcntl modules.
    import fcntl as _fcntl
    import pty as _pty
    import termios as _termios
    PTY_SUPPORTED = True
except ImportError:  # pragma: no cover - Windows
    _fcntl = None
    _pty = None
    _termios = None
    PTY_SUPPORTED = False

MAX_BUFFER_CHARS = 200_000
DEFAULT_MAX_SESSIONS = 16
MAX_SESSIONS = DEFAULT_MAX_SESSIONS
if is_windows():
    ALLOWED_SHELLS = tuple(dict.fromkeys(filter(None, (
        os.environ.get("COMSPEC") or "cmd.exe", "cmd.exe", "powershell.exe", "pwsh.exe"))))
else:
    ALLOWED_SHELLS = ("/bin/zsh", "/bin/bash", "/bin/sh")


def max_sessions() -> int:
    raw = os.environ.get("FISH_TERMINAL_MAX_SESSIONS", "")
    try:
        value = int(str(raw).strip()) if str(raw).strip() else DEFAULT_MAX_SESSIONS
    except (TypeError, ValueError):
        value = DEFAULT_MAX_SESSIONS
    return max(1, min(64, value))


def _is_utf8(value: str | None) -> bool:
    text = str(value or "").lower().replace("-", "")
    return "utf8" in text


def ensure_utf8_locale(env: dict) -> dict:
    """Make the shell emit UTF-8 (Chinese/emoji) even when the parent env is C/POSIX."""
    out = dict(env)
    if out.get("LC_ALL") and not _is_utf8(out.get("LC_ALL")):
        out["LC_ALL"] = "en_US.UTF-8"
    if out.get("LC_CTYPE") and not _is_utf8(out.get("LC_CTYPE")):
        out["LC_CTYPE"] = "en_US.UTF-8"
    if not _is_utf8(out.get("LANG")):
        out["LANG"] = "en_US.UTF-8"
    out.setdefault("PYTHONIOENCODING", "utf-8")
    out.setdefault("TERM", "xterm-256color")
    return out


class TerminalTextFilter:
    """Turn PTY output into readable plain text.

    Strips ANSI CSI/OSC escape sequences (stateful across read chunks), removes
    other control characters, handles backspace, and implements carriage-return
    line replacement so zsh prompts / progress bars do not leave garbage.
    """

    def __init__(self, preserve_sgr: bool = False) -> None:
        self._state = "normal"
        self._pending_cr = False
        self._preserve_sgr = bool(preserve_sgr)
        self._csi_params = ""

    @staticmethod
    def _erase_current_line(buffer: str) -> str:
        idx = buffer.rfind("\n")
        return buffer[:idx + 1] if idx >= 0 else ""

    def feed(self, text: str, buffer: str) -> str:
        out: list[str] = []
        for ch in text:
            if self._pending_cr:
                if ch == "\r":
                    continue
                self._pending_cr = False
                if ch == "\n":
                    out.append("\n")
                    continue
                if "\n" in out:
                    last_nl = len(out) - 1 - out[::-1].index("\n")
                    del out[last_nl + 1:]
                else:
                    out.clear()
                    buffer = self._erase_current_line(buffer)
            state = self._state
            if state == "normal":
                if ch == "\x1b":
                    self._state = "esc"
                elif ch == "\r":
                    self._pending_cr = True
                elif ch == "\x08":
                    if out:
                        out.pop()
                    elif buffer:
                        buffer = buffer[:-1]
                elif ch == "\n":
                    out.append("\n")
                elif ch == "\t":
                    out.append("\t")
                elif ord(ch) < 32 or ord(ch) == 127:
                    continue
                else:
                    out.append(ch)
            elif state == "esc":
                if ch == "[":
                    self._state = "csi"
                    self._csi_params = ""
                elif ch == "]":
                    self._state = "osc"
                elif ch in "()*+#%":
                    self._state = "skip"
                else:
                    self._state = "normal"
            elif state == "skip":
                self._state = "normal"
            elif state == "csi":
                if "@" <= ch <= "~":
                    if self._preserve_sgr and ch == "m":
                        out.append("\x1b[" + self._csi_params + "m")
                    self._csi_params = ""
                    self._state = "normal"
                elif len(self._csi_params) < 32:
                    self._csi_params += ch
            elif state == "osc":
                if ch == "\x07":
                    self._state = "normal"
                elif ch == "\x1b":
                    self._state = "osc_esc"
            elif state == "osc_esc":
                if ch == "\\":
                    self._state = "normal"
                else:
                    self._state = "osc"
        return buffer + "".join(out)


_TERMINAL_ENV_KEYS = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE",
                      "TERM", "COLORTERM", "TMPDIR", "SYSTEMROOT", "WINDIR", "COMSPEC",
                      "PATHEXT", "APPDATA", "LOCALAPPDATA", "__CF_USER_TEXT_ENCODING",
                      "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX", "SSH_AUTH_SOCK")


def _terminal_env(extra: dict | None = None) -> dict:
    env = {key: os.environ[key] for key in _TERMINAL_ENV_KEYS if key in os.environ}
    env.update({str(k): str(v) for k, v in (extra or {}).items()})
    return env


class TerminalSession:
    def __init__(self, session_id: str, cwd: str, shell: str,
                 env: dict | None = None, cols: int = 100, rows: int = 30):
        if not PTY_SUPPORTED or _pty is None:
            raise ValueError("PTY terminals are not supported on this platform")
        self.id = session_id
        self.cwd = str(cwd)
        self.shell = shell
        self.cols = max(20, min(400, int(cols or 100)))
        self.rows = max(5, min(200, int(rows or 30)))
        self._lock = threading.RLock()
        self._buffer = ""
        self._base = 0
        self._total = 0
        self._styled_buffer = ""
        self._styled_base = 0
        self._styled_total = 0
        self._text_filter = TerminalTextFilter()
        self._styled_filter = TerminalTextFilter(preserve_sgr=True)
        self._alive = True
        self._exit_code: int | None = None
        self._closed = False
        master_fd, slave_fd = _pty.openpty()
        self._master_fd = master_fd
        try:
            self._resize_locked(self.cols, self.rows)
        except OSError:
            pass
        run_env = ensure_utf8_locale(_terminal_env(env))
        try:
            self._proc = subprocess.Popen(
                [shell],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=self.cwd,
                env=run_env,
                close_fds=True,
                start_new_session=True,
            )
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            os.close(master_fd)
            os.close(slave_fd)
            raise
        finally:
            try:
                os.close(slave_fd)
            except OSError:
                pass
        os.set_blocking(master_fd, False)
        self._reader = threading.Thread(target=self._read_loop, name=f"fish-term-{session_id}", daemon=True)
        self._reader.start()

    def _resize_locked(self, cols: int, rows: int) -> None:
        if self._master_fd is None or _fcntl is None or _termios is None:
            return
        _fcntl.ioctl(self._master_fd, _termios.TIOCSWINSZ,
                     struct.pack("HHHH", int(rows), int(cols), 0, 0))

    def _feed_locked(self, text: str) -> None:
        if not text:
            return
        old_len = len(self._buffer)
        merged = self._text_filter.feed(text, self._buffer)
        self._total = max(0, self._total + len(merged) - old_len)
        self._buffer = merged
        if len(self._buffer) > MAX_BUFFER_CHARS:
            self._buffer = self._buffer[-MAX_BUFFER_CHARS:]
        self._base = max(0, self._total - len(self._buffer))
        styled_old_len = len(self._styled_buffer)
        styled_merged = self._styled_filter.feed(text, self._styled_buffer)
        self._styled_total = max(0, self._styled_total + len(styled_merged) - styled_old_len)
        self._styled_buffer = styled_merged
        if len(self._styled_buffer) > MAX_BUFFER_CHARS:
            self._styled_buffer = self._styled_buffer[-MAX_BUFFER_CHARS:]
        self._styled_base = max(0, self._styled_total - len(self._styled_buffer))

    def _read_loop(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        try:
            while True:
                fd = self._master_fd
                if fd is None:
                    break
                try:
                    chunk = os.read(fd, 4096)
                except BlockingIOError:
                    time.sleep(0.02)
                    continue
                except (OSError, TypeError):
                    break
                if not chunk:
                    break
                text = decoder.decode(chunk)
                if text:
                    with self._lock:
                        if self._master_fd is None:
                            break
                        self._feed_locked(text)
        finally:
            tail = decoder.decode(b"", final=True)
            with self._lock:
                if tail:
                    self._feed_locked(tail)
                self._alive = False
                try:
                    self._exit_code = self._proc.poll()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    self._exit_code = None

    def write(self, text: str) -> bool:
        data = str(text or "").encode("utf-8")
        if not data:
            return True
        with self._lock:
            if not self._alive or self._master_fd is None:
                return False
            fd = self._master_fd
            view = memoryview(data)
            sent = 0
            try:
                while sent < len(view):
                    n = os.write(fd, view[sent:])
                    if n <= 0:
                        return False
                    sent += n
                return True
            except OSError:
                return False

    def resize(self, cols: int, rows: int) -> bool:
        cols = max(20, min(400, int(cols or 100)))
        rows = max(5, min(200, int(rows or 30)))
        with self._lock:
            if self._master_fd is None:
                return False
            self.cols = cols
            self.rows = rows
            try:
                self._resize_locked(cols, rows)
                return True
            except OSError:
                return False

    def snapshot(self, since: int | None = None, styled_since: int | None = None) -> dict:
        with self._lock:
            cursor = self._total if since is None else max(0, int(since or 0))
            if cursor < self._base:
                output = self._buffer
                next_cursor = self._total
            elif cursor >= self._total:
                output = ""
                next_cursor = self._total
            else:
                output = self._buffer[cursor - self._base:]
                next_cursor = self._total
            scursor = self._styled_total if styled_since is None else max(0, int(styled_since or 0))
            if scursor < self._styled_base:
                styled = self._styled_buffer
                next_scursor = self._styled_total
            elif scursor >= self._styled_total:
                styled = ""
                next_scursor = self._styled_total
            else:
                styled = self._styled_buffer[scursor - self._styled_base:]
                next_scursor = self._styled_total
            exit_code = self._exit_code
            if exit_code is None:
                try:
                    exit_code = self._proc.poll()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    exit_code = None
            return {
                "id": self.id,
                "cwd": self.cwd,
                "shell": self.shell,
                "alive": bool(self._alive),
                "exit_code": exit_code,
                "cols": self.cols,
                "rows": self.rows,
                "output": output,
                "cursor": next_cursor,
                "styled": styled,
                "styled_cursor": next_scursor,
            }

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._alive = False
            fd = self._master_fd
            self._master_fd = None
            proc = self._proc
        if proc is not None:
            try:
                if proc.poll() is None:
                    if hasattr(os, "killpg") and hasattr(os, "getpgid"):
                        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    else:  # pragma: no cover - Windows
                        proc.terminate()
            except (OSError, ProcessLookupError):
                try:
                    proc.terminate()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
            try:
                proc.wait(timeout=1)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                try:
                    proc.kill()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


class TerminalManager:
    def __init__(self):
        self._lock = threading.RLock()
        self._sessions: dict[str, TerminalSession] = {}

    def list(self) -> list[dict]:
        dead = []
        with self._lock:
            sessions = list(self._sessions.values())
            for session in sessions:
                if not session._alive:
                    dead.append(session.id)
            for session_id in dead:
                self._sessions.pop(session_id, None)
        rows = []
        for session in sessions:
            if session.id in dead:
                try:
                    session.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
                continue
            snap = session.snapshot(since=session.snapshot()["cursor"])
            rows.append({
                "id": session.id, "cwd": session.cwd, "shell": session.shell,
                "alive": snap["alive"], "exit_code": snap["exit_code"],
            })
        return rows

    def create(self, base_cwd: str | pathlib.Path, cwd: str | None = None,
               shell: str | None = None, cols: int = 100, rows: int = 30,
               env: dict | None = None) -> dict:
        if not PTY_SUPPORTED:
            raise ValueError("PTY terminals are not supported on this platform")
        base = pathlib.Path(base_cwd).resolve()
        target = base
        if cwd:
            candidate = pathlib.Path(str(cwd))
            if candidate.is_absolute():
                target = candidate.resolve()
            else:
                target = (base / candidate).resolve()
            try:
                target.relative_to(base)
            except ValueError:
                raise ValueError("terminal cwd escapes workspace")
            if not target.is_dir():
                raise ValueError("terminal cwd does not exist")
        chosen = shell or default_shell()
        if chosen not in ALLOWED_SHELLS or not pathlib.Path(chosen).exists():
            raise ValueError(f"unsupported shell: {chosen}")
        with self._lock:
            for session_id in [sid for sid, sess in self._sessions.items() if not sess._alive]:
                dead = self._sessions.pop(session_id, None)
                if dead is not None:
                    try:
                        dead.close()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                        pass
            live = [session for session in self._sessions.values() if session._alive]
            if len(live) >= max_sessions():
                raise ValueError("too many open terminals")
            session_id = uuid.uuid4().hex[:10]
            session = TerminalSession(session_id, str(target), chosen, env=env,
                                      cols=cols, rows=rows)
            self._sessions[session_id] = session
            return session.snapshot()

    def _get(self, session_id: str) -> TerminalSession | None:
        with self._lock:
            return self._sessions.get(session_id)

    def snapshot(self, session_id: str, since: int | None = None,
                 styled_since: int | None = None) -> dict | None:
        session = self._get(session_id)
        if session is None:
            return None
        return session.snapshot(since=since, styled_since=styled_since)

    def write(self, session_id: str, text: str) -> bool | None:
        session = self._get(session_id)
        if session is None:
            return None
        return session.write(text)

    def resize(self, session_id: str, cols: int, rows: int) -> bool | None:
        session = self._get(session_id)
        if session is None:
            return None
        return session.resize(cols, rows)

    def close(self, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        session.close()
        return True

    def close_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session.close()
