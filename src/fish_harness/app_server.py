"""JSON-RPC app-server over stdin/stdout (Codex app-server analogue).

Methods: initialize, thread/start, thread/resume, thread/submit,
thread/compact, thread/interrupt, thread/wait, thread/list, shutdown.
Server-pushed notifications: ``thread/event`` carrying the serialized Event.
"""
from __future__ import annotations

import json

from .types import Compact, Interrupt, UserInput

__version__ = "0.1.0"


class AppServer:
    def __init__(self, runtime, stdin=None, stdout=None):
        self.runtime = runtime
        self.stdin = stdin
        self.stdout = stdout
        self.threads: dict[str, object] = {}
        self._listening = False
        self._closed = False

    # -- notifications ----------------------------------------------------
    def _write(self, message: dict) -> None:
        if self.stdout is None:
            return
        self.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.stdout.flush()

    def kernel_listener(self) -> None:
        if self._listening:
            return
        self.runtime.kernel.on("thread/event", self._on_thread_event)
        self._listening = True

    def _on_thread_event(self, event=None) -> None:
        thread_id = None
        for tid, thread in self.threads.items():
            log = getattr(thread, "log", None)
            if log is not None and log.events and log.events[-1] is event:
                thread_id = tid
                break
        if thread_id is None:
            return
        self._write({"jsonrpc": "2.0", "method": "thread/event",
                     "params": {"thread_id": thread_id,
                                "event": event.to_dict() if event is not None else None}})

    # -- dispatch ---------------------------------------------------------
    def _thread(self, params: dict):
        thread_id = params.get("thread_id")
        if thread_id not in self.threads:
            raise KeyError(f"unknown thread_id: {thread_id}")
        return self.threads[thread_id]

    def _register(self, thread) -> str:
        thread_id = thread.session_id or f"thread-{len(self.threads) + 1}"
        self.threads[thread_id] = thread
        self.kernel_listener()
        thread.start()
        return thread_id

    def _dispatch(self, method: str, params: dict):
        if method == "initialize":
            return {"serverInfo": {"name": "fish_harness", "version": __version__},
                    "capabilities": {"threads": True, "tools": True}}
        if method == "thread/start":
            thread = self.runtime.create_thread()
            thread_id = self._register(thread)
            return {"thread_id": thread_id, "session_id": thread.session_id}
        if method == "thread/resume":
            session = self.runtime.sessions.open(params["session_id"])
            existing = self.threads.get(session.session_id)
            if existing is not None and getattr(existing, "is_alive", lambda: False)():
                # Never create a second concurrent thread on one session.
                return {"thread_id": session.session_id, "session_id": session.session_id,
                        "reused": True}
            thread = self.runtime.create_thread(session=session)
            thread_id = self._register(thread)
            return {"thread_id": thread_id, "session_id": session.session_id}
        if method == "thread/submit":
            self._thread(params).submit(UserInput(text=params.get("text", "")))
            return {"ok": True}
        if method == "thread/compact":
            self._thread(params).submit(Compact(instructions=params.get("instructions", "")))
            return {"ok": True}
        if method == "thread/interrupt":
            self._thread(params).submit(Interrupt())
            return {"ok": True}
        if method == "thread/wait":
            thread = self._thread(params)
            idle = thread.wait_idle(timeout=float(params.get("timeout", 30)))
            text = thread.log.last_assistant_text() if getattr(thread, "log", None) is not None else ""
            return {"idle": idle, "text": text}
        if method == "thread/list":
            return {"thread_ids": sorted(self.threads)}
        if method == "shutdown":
            self.shutdown()
            return {"ok": True}
        if method == "sessions/list":
            from .conversations import ConversationIndex
            index = ConversationIndex(self.runtime.home, sessions=self.runtime.sessions)
            return {"sessions": index.list(include_archived=bool(params.get("all")))}
        if method == "agents/list":
            from .agents import AgentStore
            return {"agents": AgentStore(self.runtime.home).list()}
        if method == "workspaces/list":
            from .workspaces import WorkspaceStore
            return {"workspaces": WorkspaceStore(self.runtime.home).list()}
        if method == "cron/list":
            from .scheduler import CronStore
            return {"jobs": CronStore(self.runtime.home).jobs()}
        if method == "skills/list":
            return {"skills": self.runtime.skills.list()}
        if method == "plugins/list":
            from .pluginsys import PluginManager
            manager = PluginManager(self.runtime.home, cwd=str(self.runtime.cwd),
                                    config=self.runtime.config)
            return {"plugins": [{"name": name, "path": str(path), "enabled": manager.enabled(name)}
                                for name, path in manager.discover().items()]}
        if method == "mcp/list":
            from .mcp import McpManager
            return {"servers": McpManager(self.runtime.config, cwd=str(self.runtime.cwd)).list_servers()}
        if method == "gateway/status":
            from .im import Gateway
            gateway = Gateway(self.runtime.home, config=self.runtime.config, cwd=str(self.runtime.cwd))
            return {"routes": len(gateway.routes()), **gateway.status()}
        raise ValueError(f"unknown method: {method}")

    def handle(self, request: dict) -> dict | None:
        method = request.get("method", "")
        request_id = request.get("id")
        params = request.get("params") or {}
        try:
            result = self._dispatch(method, params)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            if request_id is None:
                return None
            return {"jsonrpc": "2.0", "id": request_id,
                    "error": {"code": -32000, "message": f"{type(exc).__name__}: {exc}"}}
        if request_id is None:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def serve(self) -> None:
        if self.stdin is None:
            return
        for line in self.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except ValueError:
                continue
            response = self.handle(request)
            if response is not None:
                self._write(response)
            if self._closed:
                break

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        for thread in list(self.threads.values()):
            try:
                thread.stop(timeout=2)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            self.runtime.mcp.close_all()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
