"""Built-in tools: filesystem, patch, shell, glob, grep."""
from __future__ import annotations

import json
import pathlib
import re
import subprocess

from .patch import apply_patch
from .permissions import SENSITIVE_WRITE_DIRS
from .sandbox import SandboxPolicy, build_sandbox_command, sandbox_available
from .tools import ToolRegistry

MAX_RESULTS = 200


def _resolve(tc, path: str) -> pathlib.Path:
    candidate = pathlib.Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = pathlib.Path(tc.cwd) / candidate
    return candidate.resolve()


def read_file(tc, args):
    target = _resolve(tc, args["path"])
    text = target.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start = int(args.get("start_line") or 1)
    end = int(args.get("end_line") or len(lines))
    return "\n".join(f"{i}|{line}" for i, line in enumerate(lines, 1) if start <= i <= end)


def write_file(tc, args):
    target = _resolve(tc, args["path"])
    target.parent.mkdir(parents=True, exist_ok=True)
    content = args.get("content", "")
    target.write_text(content, encoding="utf-8")
    return f"wrote {len(content)} chars to {args['path']}"


def edit_file(tc, args):
    target = _resolve(tc, args["path"])
    text = target.read_text(encoding="utf-8")
    old, new = args["old_string"], args["new_string"]
    count = text.count(old)
    if count == 0:
        raise ValueError("old_string not found")
    if count > 1:
        raise ValueError("old_string is not unique; provide more context")
    target.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"edited {args['path']}"


def apply_patch_tool(tc, args):
    from .patch import _parse
    permissions = getattr(tc, "permissions", None)
    if permissions is not None:
        for op in _parse(args["patch"]):
            verdict = permissions.check_path(op["path"], write=True)
            if verdict.action != "allow":
                raise PermissionError(verdict.reason or "patch path denied")
    result = apply_patch(pathlib.Path(tc.cwd), args["patch"])
    return json.dumps(result, ensure_ascii=False)


def shell(tc, args):
    command = args["command"]
    try:
        timeout = int(args.get("timeout") or 30)
    except (TypeError, ValueError):
        timeout = 30
    timeout = max(1, min(timeout, 600))
    cwd = str(pathlib.Path(tc.cwd).resolve())
    home = pathlib.Path.home()
    policy = SandboxPolicy(
        writable=[cwd, "/private/tmp"],
        readable=["/bin", "/usr", "/etc", "/System", "/Library", "/private/var", "/private/tmp",
                  "/dev", cwd],
        allow_network=False,
        denied_reads=[str(home / name) for name in SENSITIVE_WRITE_DIRS],
    )
    argv, enforced = build_sandbox_command(["/bin/sh", "-c", command], policy, cwd)
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        output += f"\n[exit code {proc.returncode}]"
    if not enforced and not sandbox_available():
        output += "\n[sandbox: OS sandbox unavailable on this platform; policy gates only]"
    return output, proc.returncode != 0


def glob_tool(tc, args):
    root = pathlib.Path(tc.cwd).resolve()
    matches = []
    for path in sorted(root.glob(args["pattern"])):
        if path.is_file():
            matches.append(path.relative_to(root).as_posix())
        if len(matches) >= MAX_RESULTS:
            break
    return "\n".join(matches) if matches else "(no matches)"


def grep_tool(tc, args):
    root = pathlib.Path(tc.cwd).resolve()
    base = root / args.get("path", ".")
    if base.is_file():
        files = [base]
    else:
        files = [p for p in sorted(base.rglob("*")) if p.is_file()
                 and ".git" not in p.parts and p.stat().st_size < 2_000_000]
    try:
        pattern = re.compile(args["pattern"])
    except re.error as exc:
        raise ValueError(f"invalid regex: {exc}")
    hits = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                rel = path.relative_to(root).as_posix()
                hits.append(f"{rel}:{lineno}: {line.strip()}")
                if len(hits) >= MAX_RESULTS:
                    return "\n".join(hits)
    return "\n".join(hits) if hits else "(no matches)"


def register_builtin_tools(registry: ToolRegistry, root=".") -> ToolRegistry:
    schema = lambda props, required=(): {
        "type": "object", "properties": props, "required": list(required)}

    registry.register({
        "name": "read_file", "toolset": "core", "read_only": True,
        "description": "Read a text file with 1-based line numbers.",
        "parameters": schema({"path": {"type": "string"}, "start_line": {"type": "integer"},
                              "end_line": {"type": "integer"}}, ["path"]),
        "handler": read_file})
    registry.register({
        "name": "write_file", "toolset": "core",
        "description": "Create or overwrite a file inside the workspace.",
        "parameters": schema({"path": {"type": "string"}, "content": {"type": "string"}},
                             ["path", "content"]),
        "handler": write_file})
    registry.register({
        "name": "edit_file", "toolset": "core",
        "description": "Replace one unique occurrence of old_string with new_string.",
        "parameters": schema({"path": {"type": "string"}, "old_string": {"type": "string"},
                              "new_string": {"type": "string"}},
                             ["path", "old_string", "new_string"]),
        "handler": edit_file})
    registry.register({
        "name": "apply_patch", "toolset": "core",
        "description": "Apply a Codex-style patch (*** Begin Patch ... *** End Patch).",
        "parameters": schema({"patch": {"type": "string"}}, ["patch"]),
        "handler": apply_patch_tool})
    registry.register({
        "name": "shell", "toolset": "core",
        "description": "Run a shell command in the workspace (sandboxed when available).",
        "parameters": schema({"command": {"type": "string"}, "timeout": {"type": "integer"}},
                             ["command"]),
        "handler": shell})
    registry.register({
        "name": "glob", "toolset": "core", "read_only": True,
        "description": "List files matching a workspace glob pattern.",
        "parameters": schema({"pattern": {"type": "string"}}, ["pattern"]),
        "handler": glob_tool})
    registry.register({
        "name": "grep", "toolset": "core", "read_only": True,
        "description": "Search files for a regular expression.",
        "parameters": schema({"pattern": {"type": "string"}, "path": {"type": "string"}},
                             ["pattern"]),
        "handler": grep_tool})
    return registry
