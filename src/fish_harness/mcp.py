"""Minimal MCP (Model Context Protocol) stdio client and tool registration.

Speaks newline-delimited JSON-RPC 2.0: initialize -> notifications/initialized
-> tools/list -> tools/call. Discovered tools are exposed to the model as
``mcp__<server>__<tool>`` (Claude Code naming).
"""
from __future__ import annotations

import json
import os
import subprocess

__version__ = "0.1.0"


class McpError(RuntimeError):
    pass


class McpClient:
    def __init__(self, name: str, command: str, args=None, env=None, cwd=None, timeout: float = 15):
        self.name = name
        self.command = command
        self.args = list(args or [])
        self.env = dict(env or {})
        self.cwd = cwd
        self.timeout = timeout
        self._proc: subprocess.Popen | None = None
        self._next_id = 0

    def start(self) -> None:
        if self._proc is not None:
            return
        env = dict(os.environ)
        env.update({k: str(v) for k, v in self.env.items()})
        self._proc = subprocess.Popen(
            [self.command, *self.args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, cwd=self.cwd, env=env, bufsize=1)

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
        self.start()
        self._next_id += 1
        request_id = self._next_id
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}})
        assert self._proc is not None and self._proc.stdout is not None
        while True:
            line = self._proc.stdout.readline()
            if not line:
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
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "fish_harness", "version": __version__},
        })
        self.notify("notifications/initialized")
        return result

    def list_tools(self) -> list[dict]:
        return list(self.request("tools/list", {}).get("tools") or [])

    def call_tool(self, name: str, arguments: dict | None = None):
        result = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        parts = [str(item.get("text", "")) for item in result.get("content") or []
                 if isinstance(item, dict) and item.get("type") == "text"]
        text = "\n".join(parts)
        if result.get("isError"):
            return text, True
        return text

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


class McpManager:
    def __init__(self, config: dict, cwd="."):
        self.servers = dict((config or {}).get("mcp_servers") or {})
        self.cwd = cwd
        self.clients: dict[str, McpClient] = {}

    def register_tools(self, registry):
        for server, spec in self.servers.items():
            if not isinstance(spec, dict) or not spec.get("command"):
                continue
            client = McpClient(server, spec["command"], spec.get("args"), spec.get("env"),
                               spec.get("cwd") or self.cwd, spec.get("timeout", 15))
            client.start()
            client.initialize()
            self.clients[server] = client
            for tool in client.list_tools():
                tool_name = tool.get("name")
                if not tool_name:
                    continue
                full_name = f"mcp__{server}__{tool_name}"

                def _handler(tc, args, _client=client, _name=tool_name):
                    return _client.call_tool(_name, args)

                registry.register({
                    "name": full_name,
                    "description": tool.get("description", ""),
                    "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                    "handler": _handler,
                    "toolset": "mcp",
                    "read_only": False,
                })
        return registry

    def close_all(self) -> None:
        for client in self.clients.values():
            client.close()
        self.clients.clear()
