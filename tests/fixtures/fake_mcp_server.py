#!/usr/bin/env python3
"""Minimal fake MCP stdio server used by tests (JSON-RPC line protocol)."""
import json
import sys


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    request = json.loads(line)
    method = request.get("method")
    request_id = request.get("id")
    if request_id is None:
        continue
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"protocolVersion": "2024-11-05",
                         "capabilities": {"tools": {}},
                         "serverInfo": {"name": "fake-mcp", "version": "0.1.0"}}})
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"tools": [{"name": "echo", "description": "Echo text back",
                                    "inputSchema": {"type": "object",
                                                    "properties": {"text": {"type": "string"}},
                                                    "required": ["text"]}}]}})
    elif method == "tools/call":
        params = request.get("params") or {}
        text = ((params.get("arguments") or {}).get("text")) or ""
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"content": [{"type": "text", "text": f"mcp-echo:{text}"}],
                         "isError": False}})
    else:
        send({"jsonrpc": "2.0", "id": request_id,
              "error": {"code": -32601, "message": "method not found"}})
