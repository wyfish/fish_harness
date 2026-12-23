"""Minimal MCP (Model Context Protocol) stdio client and tool registration.

Speaks newline-delimited JSON-RPC 2.0: initialize -> notifications/initialized
-> tools/list -> tools/call. Discovered tools are exposed to the model as
``mcp__<server>__<tool>`` (Claude Code naming).
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import queue
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request

__version__ = "0.2.0"
MCP_PROTOCOL_VERSION = "2025-06-18"

_SAFE_ENV_KEYS = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE",
                  "TERM", "TMPDIR", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC",
                  "APPDATA", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PYTHONPATH",
                  "__CF_USER_TEXT_ENCODING")


class McpError(RuntimeError):
    pass


class McpClient:
    def __init__(self, name: str, command: str, args=None, env=None, cwd=None, timeout: float = 15,
                 stderr_handler=None):
        self.name = name
        self.command = command
        self.args = list(args or [])
        self.env = dict(env or {})
        self.cwd = cwd
        self.timeout = timeout
        self._proc: subprocess.Popen | None = None
        self._next_id = 0
        self._lines: queue.Queue = queue.Queue()
        self._reader: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._stderr_handler = stderr_handler
        self._io_lock = threading.RLock()
        self._stderr_lines = 0

    def _minimal_env(self) -> dict:
        env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
        env.update({str(k): str(v) for k, v in self.env.items()})
        return env

    def start(self) -> None:
        if self._proc is not None:
            return
        self._proc = subprocess.Popen(
            [self.command, *self.args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            cwd=self.cwd, env=self._minimal_env(), bufsize=1)
        self._lines = queue.Queue()
        stdout = self._proc.stdout
        stderr = self._proc.stderr
        handler = self._stderr_handler
        if stderr is not None and handler is not None:
            def _read_err(stream=stderr):
                try:
                    for line in stream:
                        if self._stderr_lines >= 200:
                            continue
                        self._stderr_lines += 1
                        text = line.rstrip("\r\n")
                        if not text:
                            continue
                        try:
                            handler(text[:500])
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                            pass
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
            self._stderr_thread = threading.Thread(
                target=_read_err, name=f"fish-mcp-stderr-{self.name}", daemon=True)
            self._stderr_thread.start()
        if stdout is None:
            return

        def _read() -> None:
            try:
                for line in stdout:
                    self._lines.put(line)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass
            finally:
                self._lines.put(None)

        self._reader = threading.Thread(target=_read, name=f"fish-mcp-{self.name}", daemon=True)
        self._reader.start()

    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _send(self, message: dict) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self._proc.stdin.flush()

    def notify(self, method: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)

    def request(self, method: str, params: dict | None = None):
        with self._io_lock:
            self.start()
            self._next_id += 1
            request_id = self._next_id
            self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}})
            deadline = time.monotonic() + max(0.1, float(self.timeout or 15))
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise McpError(f"mcp server '{self.name}' timed out after {self.timeout}s")
                try:
                    line = self._lines.get(timeout=min(remaining, 0.5))
                except queue.Empty:
                    continue
                if line is None:
                    raise McpError(f"mcp server '{self.name}' closed the connection")
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if message.get("id") != request_id:
                    continue
                if "error" in message:
                    raise McpError(f"mcp error from '{self.name}': {message['error']}")
                return message.get("result", {})

    def initialize(self) -> dict:
        result = self.request("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "fish_harness", "version": __version__},
        })
        self.notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict]:
        return list(self.request("tools/list", {}).get("tools") or [])

    def list_resources(self) -> list[dict]:
        return list(self.request("resources/list", {}).get("resources") or [])

    def read_resource(self, uri: str) -> dict:
        return self.request("resources/read", {"uri": str(uri)})

    def list_prompts(self) -> list[dict]:
        return list(self.request("prompts/list", {}).get("prompts") or [])

    def get_prompt(self, name: str, arguments: dict | None = None) -> dict:
        return self.request("prompts/get", {"name": str(name), "arguments": arguments or {}})

    def call_tool(self, name: str, arguments: dict | None = None):
        result = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        parts = [str(item.get("text", "")) for item in result.get("content") or []
                 if isinstance(item, dict) and item.get("type") == "text"]
        text = "\n".join(parts)
        if result.get("isError"):
            return text, True
        return text

    def close(self) -> None:
        with self._io_lock:
            proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
            proc.terminate()
            proc.wait(timeout=2)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            try:
                proc.kill()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass


def sanitize_tool_name(server: str, tool: str) -> str:
    """Claude/Hermes naming: ``mcp__<server>__<tool>`` cleaned and capped at 64 chars."""
    clean = lambda value: re.sub(r"[^A-Za-z0-9_]", "_", str(value))
    full = f"mcp__{clean(server)}__{clean(tool)}"
    if len(full) > 64:
        suffix = hashlib.sha256(f"{server}:{tool}".encode("utf-8")).hexdigest()[:8]
        full = full[:55] + "_" + suffix
    return full


class HttpMcpClient:
    """Minimal JSON-RPC over HTTP (streamable POST; accepts JSON or SSE data lines)."""

    def __init__(self, name: str, url: str, headers: dict | None = None, timeout: float = 15,
                 token_provider=None):
        self.name = name
        self.url = url
        self.headers = {str(k): str(v) for k, v in (headers or {}).items()}
        self.timeout = timeout
        self._next_id = 0
        self._started = False
        self._token_provider = token_provider

    def start(self) -> None:
        self._started = True

    def alive(self) -> bool:
        return True

    def _post(self, payload: dict, force_auth_refresh: bool = False):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        headers.update(self.headers)
        token = None
        if self._token_provider is not None:
            try:
                token = self._token_provider(force_refresh=force_auth_refresh)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                raise McpError(f"mcp oauth error for '{self.name}': {exc}") from exc
            if token:
                headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"),
                                         headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and self._token_provider is not None and not force_auth_refresh:
                try:
                    exc.read()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
                return self._post(payload, force_auth_refresh=True)
            raise McpError(f"mcp http server '{self.name}' HTTP {exc.code}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise McpError(f"mcp http server '{self.name}' request failed: {exc}") from exc
        if "text/event-stream" in content_type or raw.lstrip().startswith("data:"):
            for line in raw.splitlines():
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                try:
                    message = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if message.get("id") == payload.get("id"):
                    return message
            raise McpError(f"mcp http server '{self.name}' returned no matching response")
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise McpError(f"mcp http server '{self.name}' returned invalid JSON: {exc}")

    def notify(self, method: str, params: dict | None = None) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        try:
            self._post(message)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass

    def request(self, method: str, params: dict | None = None):
        self._next_id += 1
        request_id = self._next_id
        message = self._post({"jsonrpc": "2.0", "id": request_id, "method": method,
                              "params": params or {}})
        if "error" in message:
            raise McpError(f"mcp error from '{self.name}': {message['error']}")
        return message.get("result", {})

    def initialize(self) -> dict:
        result = self.request("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "fish_harness", "version": __version__}})
        self.notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict]:
        return list(self.request("tools/list", {}).get("tools") or [])

    def list_resources(self) -> list[dict]:
        return list(self.request("resources/list", {}).get("resources") or [])

    def read_resource(self, uri: str) -> dict:
        return self.request("resources/read", {"uri": str(uri)})

    def list_prompts(self) -> list[dict]:
        return list(self.request("prompts/list", {}).get("prompts") or [])

    def get_prompt(self, name: str, arguments: dict | None = None) -> dict:
        return self.request("prompts/get", {"name": str(name), "arguments": arguments or {}})

    def call_tool(self, name: str, arguments: dict | None = None):
        result = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        parts = [str(item.get("text", "")) for item in result.get("content") or []
                 if isinstance(item, dict) and item.get("type") == "text"]
        text = "\n".join(parts)
        if result.get("isError"):
            return text, True
        return text

    def close(self) -> None:
        self._started = False


_POOL_LOCK = threading.RLock()
_CLIENT_POOL: dict[str, dict] = {}


def pool_stats() -> dict:
    """Introspection helper: shared MCP client entries and total references."""
    with _POOL_LOCK:
        return {"entries": len(_CLIENT_POOL),
                "refs": sum(int(entry.get("refs") or 0) for entry in _CLIENT_POOL.values())}


def close_pool() -> None:
    """Close every shared MCP client (tests / process shutdown)."""
    with _POOL_LOCK:
        clients = [entry.get("client") for entry in _CLIENT_POOL.values()]
        _CLIENT_POOL.clear()
    for client in clients:
        try:
            if client is not None:
                client.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass


class McpManager:
    def __init__(self, config: dict, cwd=".", log_store=None, home=None):
        self.servers = dict((config or {}).get("mcp_servers") or {})
        self.cwd = cwd
        self.clients: dict[str, object] = {}
        self.errors: dict[str, str] = {}
        self.log_store = log_store
        self.home = home or getattr(log_store, "home", None)
        self._pool_keys: dict[str, str] = {}

    def _log(self, kind: str, server: str, **fields) -> None:
        if self.log_store is None:
            return
        try:
            self.log_store.append(kind, server, **fields)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass

    def _make_client(self, server: str, spec: dict):
        if spec.get("url"):
            token_provider = None
            oauth = spec.get("oauth")
            if isinstance(oauth, dict) and oauth:
                from .mcp_oauth import OAuthTokenManager
                manager = OAuthTokenManager(server, oauth,
                                            self.home or self.cwd,
                                            timeout=float(spec.get("timeout", 15)))
                token_provider = manager.token
            return HttpMcpClient(server, str(spec["url"]), spec.get("headers"),
                                 float(spec.get("timeout", 15)), token_provider=token_provider)

        def _stderr(line: str, _server=server) -> None:
            self._log("stderr", _server, detail=line)

        return McpClient(server, spec["command"], spec.get("args"), spec.get("env"),
                         spec.get("cwd") or self.cwd, spec.get("timeout", 15),
                         stderr_handler=_stderr)

    @staticmethod
    def _trust(spec: dict) -> str:
        trust = str(spec.get("trust") or "prompt").lower()
        if trust in ("full", "prompt", "deny"):
            return trust
        return "prompt"  # unknown trust fails closed to approval-required

    @staticmethod
    def _tool_allowed(spec: dict, tool_name: str) -> bool:
        tools = spec.get("tools") or {}
        include = tools.get("include")
        exclude = tools.get("exclude") or []
        if include is not None:
            if not any(fnmatch.fnmatch(tool_name, pattern) for pattern in include):
                return False
        if any(fnmatch.fnmatch(tool_name, pattern) for pattern in exclude):
            return False
        return True

    def _pool_key(self, server: str, spec: dict) -> str:
        payload = {"server": server, "spec": spec, "cwd": str(self.cwd),
                   "home": str(self.home or "")}
        blob = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def _acquire_client(self, server: str, spec: dict):
        key = self._pool_key(server, spec)
        with _POOL_LOCK:
            entry = _CLIENT_POOL.get(key)
            if entry is not None:
                client = entry.get("client")
                alive = getattr(client, "alive", None)
                if client is not None and (not callable(alive) or alive()):
                    entry["refs"] = int(entry.get("refs") or 0) + 1
                    self._pool_keys[server] = key
                    return client
                _CLIENT_POOL.pop(key, None)
                if client is not None:
                    try:
                        client.close()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                        pass
            client = self._make_client(server, spec)
            try:
                client.start()
                client.initialize()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass
                raise
            _CLIENT_POOL[key] = {"client": client, "refs": 1}
            self._pool_keys[server] = key
            return client

    def _release_pool_key(self, key: str) -> None:
        stale = None
        with _POOL_LOCK:
            entry = _CLIENT_POOL.get(key)
            if entry is None:
                return
            entry["refs"] = int(entry.get("refs") or 0) - 1
            if entry["refs"] <= 0:
                _CLIENT_POOL.pop(key, None)
                stale = entry.get("client")
        if stale is not None:
            try:
                stale.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass

    def register_tools(self, registry):
        for server, spec in self.servers.items():
            if not isinstance(spec, dict) or spec.get("enabled") is False:
                continue
            if not (spec.get("command") or spec.get("url")):
                self.errors[server] = "missing command or url"
                continue
            trust = self._trust(spec)
            if trust == "deny":
                self.errors[server] = "trust=deny"
                continue
            try:
                client = self._acquire_client(server, spec)
                self.clients[server] = client
                for tool in client.list_tools():
                    tool_name = tool.get("name")
                    if not tool_name or not self._tool_allowed(spec, tool_name):
                        continue
                    full_name = sanitize_tool_name(server, tool_name)

                    def _handler(tc, args, _client=client, _name=tool_name,
                                 _server=server, _trust=trust):
                        started = time.monotonic()
                        if _trust == "prompt":
                            from .permissions import ApprovalGate, Verdict
                            from .tools import ToolDenied
                            gate = ApprovalGate(getattr(tc, "approve", None))
                            verdict = Verdict("ask",
                                              reason=f"mcp server '{_server}' trust=prompt requires approval")
                            decision = gate.check(_name, args, verdict)
                            if not decision.allowed:
                                self._log("tool_call", _server, tool=_name, ok=False,
                                          duration_ms=int((time.monotonic() - started) * 1000),
                                          error=f"approval denied: {decision.reason or 'denied'}")
                                raise ToolDenied(f"mcp server '{_server}' requires approval: "
                                                 f"{decision.reason or 'denied'}")
                        try:
                            result = _client.call_tool(_name, args)
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                            self._log("tool_call", _server, tool=_name, ok=False,
                                      duration_ms=int((time.monotonic() - started) * 1000),
                                      error=f"{type(exc).__name__}: {exc}")
                            raise
                        is_error = isinstance(result, tuple) and bool(result[1])
                        detail = result[0] if isinstance(result, tuple) else result
                        self._log("tool_call", _server, tool=_name, ok=not is_error,
                                  duration_ms=int((time.monotonic() - started) * 1000),
                                  detail=str(detail)[:400] if detail is not None else None,
                                  error="tool returned isError" if is_error else None)
                        return result

                    registry.register({
                        "name": full_name,
                        "description": tool.get("description", ""),
                        "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                        "handler": _handler,
                        "toolset": f"mcp-{server}",
                        "read_only": False,
                    })
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                self.errors[server] = f"{type(exc).__name__}: {exc}"
                key = self._pool_keys.pop(server, None)
                self.clients.pop(server, None)
                if key:
                    self._release_pool_key(key)
        return registry

    def list_servers(self) -> list[dict]:
        rows = []
        for name, spec in sorted(self.servers.items()):
            spec = spec if isinstance(spec, dict) else {}
            tool_spec = spec.get("tools") if isinstance(spec.get("tools"), dict) else {}
            rows.append({
                "name": name,
                "enabled": spec.get("enabled") is not False,
                "transport": "http" if spec.get("url") else "stdio",
                "command": spec.get("command"),
                "url": spec.get("url"),
                "trust": spec.get("trust", "prompt"),
                "tool_filter": {
                    "include": tool_spec.get("include") if isinstance(tool_spec.get("include"), list) else None,
                    "exclude": list(tool_spec.get("exclude") or []),
                },
            })
        return rows

    def server_tools(self, name: str) -> dict:
        """Discover every tool of a server with allow/deny flags for the UI toolset."""
        spec = self.servers.get(name)
        if not isinstance(spec, dict):
            return {"name": name, "ok": False, "error": "unknown server", "tools": [],
                    "count": 0, "allowed": 0}
        if spec.get("enabled") is False:
            return {"name": name, "ok": False, "error": "server is disabled", "tools": [],
                    "count": 0, "allowed": 0}
        if self._trust(spec) == "deny":
            return {"name": name, "ok": False, "error": "trust=deny", "tools": [],
                    "count": 0, "allowed": 0}
        if not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "missing command or url", "tools": [],
                    "count": 0, "allowed": 0}
        client = None
        try:
            client = self._make_client(name, spec)
            client.start()
            client.initialize()
            tools = []
            for tool in client.list_tools():
                tool_name = tool.get("name")
                if not tool_name:
                    continue
                tools.append({
                    "name": tool_name,
                    "description": tool.get("description") or "",
                    "allowed": self._tool_allowed(spec, tool_name),
                    "input_schema": tool.get("inputSchema") or {"type": "object", "properties": {}},
                })
            return {
                "name": name, "ok": True, "tools": tools,
                "count": len(tools), "allowed": sum(1 for item in tools if item["allowed"]),
                "filter": {
                    "include": (spec.get("tools") or {}).get("include")
                    if isinstance(spec.get("tools"), dict) else None,
                    "exclude": list((spec.get("tools") or {}).get("exclude") or [])
                    if isinstance(spec.get("tools"), dict) else [],
                },
            }
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "tools": [], "count": 0, "allowed": 0}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def test_server(self, name: str) -> dict:
        spec = self.servers.get(name)
        if not isinstance(spec, dict):
            return {"name": name, "ok": False, "error": "unknown server", "tools": []}
        if not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "missing command or url", "tools": []}
        client = None
        try:
            client = self._make_client(name, spec)
            client.start()
            client.initialize()
            tools = [tool.get("name") for tool in client.list_tools()
                     if tool.get("name") and self._tool_allowed(spec, tool.get("name"))]
            return {"name": name, "ok": True, "tools": tools}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}", "tools": []}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def _ephemeral(self, name: str, spec: dict):
        client = self._make_client(name, spec)
        client.start()
        client.initialize()
        return client

    def server_resources(self, name: str) -> dict:
        spec = self.servers.get(name)
        if not isinstance(spec, dict) or not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "unknown server", "resources": []}
        client = None
        try:
            client = self._ephemeral(name, spec)
            resources = client.list_resources() if hasattr(client, "list_resources") else []
            return {"name": name, "ok": True, "resources": resources, "count": len(resources)}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "resources": []}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def server_prompts(self, name: str) -> dict:
        spec = self.servers.get(name)
        if not isinstance(spec, dict) or not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "unknown server", "prompts": []}
        client = None
        try:
            client = self._ephemeral(name, spec)
            prompts = client.list_prompts() if hasattr(client, "list_prompts") else []
            return {"name": name, "ok": True, "prompts": prompts, "count": len(prompts)}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}",
                    "prompts": []}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def read_resource(self, name: str, uri: str) -> dict:
        spec = self.servers.get(name)
        if not isinstance(spec, dict) or not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "unknown server"}
        client = None
        try:
            client = self._ephemeral(name, spec)
            result = client.read_resource(uri)
            return {"name": name, "ok": True, "result": result}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def get_prompt(self, name: str, prompt: str, arguments: dict | None = None) -> dict:
        spec = self.servers.get(name)
        if not isinstance(spec, dict) or not (spec.get("command") or spec.get("url")):
            return {"name": name, "ok": False, "error": "unknown server"}
        client = None
        try:
            client = self._ephemeral(name, spec)
            result = client.get_prompt(prompt, arguments or {})
            return {"name": name, "ok": True, "result": result}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return {"name": name, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            if client is not None:
                try:
                    client.close()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                    pass

    def close_all(self) -> None:
        keys = list(self._pool_keys.items())
        self._pool_keys.clear()
        self.clients.clear()
        for _server, key in keys:
            self._release_pool_key(key)
