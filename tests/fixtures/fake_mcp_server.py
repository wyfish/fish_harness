#!/usr/bin/env python3
"""Minimal fake MCP stdio server used by tests (JSON-RPC line protocol)."""
import json
import sys


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


if "--stderr" in sys.argv:
    sys.stderr.write("fake mcp stderr: token=secret-stderr-token ready\n")
    sys.stderr.flush()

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
        requested = (request.get("params") or {}).get("protocolVersion") or "2025-06-18"
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"protocolVersion": requested,
                         "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                         "serverInfo": {"name": "fake-mcp", "version": "0.2.0"}}})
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
    elif method == "resources/list":
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"resources": [{"uri": "file:///demo.txt", "name": "demo",
                                        "mimeType": "text/plain"}]}})
    elif method == "resources/read":
        uri = (request.get("params") or {}).get("uri") or ""
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"contents": [{"uri": uri, "mimeType": "text/plain",
                                       "text": f"resource:{uri}"}]}})
    elif method == "prompts/list":
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"prompts": [{"name": "greet", "description": "Greeting prompt",
                                      "arguments": [{"name": "who", "required": False}]}]}})
    elif method == "prompts/get":
        params = request.get("params") or {}
        who = ((params.get("arguments") or {}).get("who")) or "world"
        send({"jsonrpc": "2.0", "id": request_id,
              "result": {"description": "Greeting prompt",
                         "messages": [{"role": "user",
                                       "content": {"type": "text", "text": f"hello {who}"}}]}})
    else:
        send({"jsonrpc": "2.0", "id": request_id,
              "error": {"code": -32601, "message": "method not found"}})
