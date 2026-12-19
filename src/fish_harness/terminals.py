"""Persistent PTY terminal sessions for the desktop workspace panel.

Pure stdlib: ``pty.openpty`` + ``subprocess.Popen`` + a reader thread per
session. Output is kept in a bounded buffer and served incrementally so the
SwiftUI panel can poll for new bytes without losing scrollback.
"""
from __future__ import annotations

import fcntl
import os
import pathlib
import pty
import signal
import struct
import subprocess
import termios
import threading
import time
import uuid

MAX_BUFFER_CHARS = 200_000
MAX_SESSIONS = 8
ALLOWED_SHELLS = ("/bin/zsh", "/bin/bash", "/bin/sh")


class TerminalSession:
    def __init__(self, session_id: str, cwd: str, shell: str,
                 env: dict | None = None, cols: int = 100, rows: int = 30):
        self.id = session_id
        self.cwd = str(cwd)
        self.shell = shell
        self.cols = max(20, min(400, int(cols or 100)))
        self.rows = max(5, min(200, int(rows or 30)))
        self._lock = threading.RLock()
        self._buffer = ""
        self._base = 0
        self._total = 0
        self._alive = True
        self._exit_code: int | None = None
        self._closed = False
        master_fd, slave_fd = pty.openpty()
        self._master_fd = master_fd
        try:
            self._resize_locked(self.cols, self.rows)
        except OSError:
            pass
        run_env = dict(env or os.environ)
        run_env.setdefault("TERM", "xterm-256color")
        run_env.setdefault("LANG", "en_US.UTF-8")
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
        except Exception:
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
        if self._master_fd is None:
            return
        fcntl.ioctl(self._master_fd, termios.TIOCSWINSZ,
                    struct.pack("HHHH", int(rows), int(cols), 0, 0))

    def _append_locked(self, text: str) -> None:
        if not text:
            return
        self._buffer += text
        self._total += len(text)
        if len(self._buffer) > MAX_BUFFER_CHARS:
            drop = len(self._buffer) - MAX_BUFFER_CHARS
            self._buffer = self._buffer[drop:]
            self._base += drop

    def _read_loop(self) -> None:
        try:
            while True:
                try:
                    chunk = os.read(self._master_fd, 4096)
                except BlockingIOError:
                    time.sleep(0.02)
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                with self._lock:
                    self._append_locked(chunk.decode("utf-8", errors="replace"))
        finally:
            with self._lock:
                self._alive = False
                try:
                    self._exit_code = self._proc.poll()
                except Exception:
                    self._exit_code = None

    def write(self, text: str) -> bool:
        data = str(text or "").encode("utf-8")
        if not data:
            return True
        with self._lock:
            if not self._alive or self._master_fd is None:
                return False
            fd = self._master_fd
        try:
            os.write(fd, data)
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

    def snapshot(self, since: int | None = None) -> dict:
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
            exit_code = self._exit_code
            if exit_code is None:
                try:
                    exit_code = self._proc.poll()
                except Exception:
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
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (OSError, ProcessLookupError):
                try:
                    proc.terminate()
                except Exception:
                    pass
            try:
                proc.wait(timeout=1)
            except Exception:
                try:
                    proc.kill()
                except Exception:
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
        with self._lock:
            sessions = list(self._sessions.values())
        rows = []
        for session in sessions:
            snap = session.snapshot(since=session.snapshot()["cursor"])
            rows.append({
                "id": session.id, "cwd": session.cwd, "shell": session.shell,
                "alive": snap["alive"], "exit_code": snap["exit_code"],
            })
        return rows

    def create(self, base_cwd: str | pathlib.Path, cwd: str | None = None,
               shell: str | None = None, cols: int = 100, rows: int = 30,
               env: dict | None = None) -> dict:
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
        chosen = shell or ("/bin/zsh" if pathlib.Path("/bin/zsh").exists() else "/bin/sh")
        if chosen not in ALLOWED_SHELLS or not pathlib.Path(chosen).exists():
            raise ValueError(f"unsupported shell: {chosen}")
        with self._lock:
            live = [session for session in self._sessions.values() if session._alive]
            if len(live) >= MAX_SESSIONS:
                raise ValueError("too many open terminals")
            session_id = uuid.uuid4().hex[:10]
            session = TerminalSession(session_id, str(target), chosen, env=env,
                                      cols=cols, rows=rows)
            self._sessions[session_id] = session
            return session.snapshot()

    def _get(self, session_id: str) -> TerminalSession | None:
        with self._lock:
            return self._sessions.get(session_id)

    def snapshot(self, session_id: str, since: int | None = None) -> dict | None:
        session = self._get(session_id)
        if session is None:
            return None
        return session.snapshot(since=since)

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
