"""Built-in tools: filesystem, patch, shell, glob, grep."""
from __future__ import annotations

import json
import os
import pathlib
import re
import signal
import subprocess

from .patch import apply_patch
from .permissions import SENSITIVE_WRITE_DIRS, is_sensitive_path
from .platform_utils import is_windows, run_shell, shell_argv
from .sandbox import SandboxPolicy, build_sandbox_command, sandbox_available
from .tools import ToolRegistry

MAX_RESULTS = 200
DEFAULT_READ_MAX_CHARS = 200_000
DEFAULT_SHELL_MAX_OUTPUT_CHARS = 100_000


def _limit(tc, key: str, default: int) -> int:
    config = getattr(tc, "config", None)
    if isinstance(config, dict):
        try:
            value = int(config.get(key) or default)
            if value > 0:
                return value
        except (TypeError, ValueError):
            pass
    return default


def _atomic_write(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def _resolve(tc, path: str) -> pathlib.Path:
    candidate = pathlib.Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = pathlib.Path(tc.cwd) / candidate
    return candidate.resolve()


def _check_readable(tc, target: pathlib.Path) -> None:
    permissions = getattr(tc, "permissions", None)
    if permissions is not None:
        verdict = permissions.check_path(str(target), write=False)
        if verdict.action != "allow":
            raise PermissionError(verdict.reason or "path denied")
    elif is_sensitive_path(target):
        raise PermissionError(f"sensitive path: {target}")


def read_file(tc, args):
    target = _resolve(tc, args["path"])
    _check_readable(tc, target)
    text = target.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start = int(args.get("start_line") or 1)
    end = int(args.get("end_line") or len(lines))
    out = "\n".join(f"{i}|{line}" for i, line in enumerate(lines, 1) if start <= i <= end)
    limit = _limit(tc, "read_file_max_chars", DEFAULT_READ_MAX_CHARS)
    if len(out) > limit:
        out = out[:limit] + f"\n...[truncated {len(out) - limit} chars; pass start_line/end_line]"
    return out


def write_file(tc, args):
    target = _resolve(tc, args["path"])
    content = args.get("content", "")
    _atomic_write(target, content)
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
    _atomic_write(target, text.replace(old, new, 1))
    return f"edited {args['path']}"


def apply_patch_tool(tc, args):
    from .patch import _parse, PatchError
    permissions = getattr(tc, "permissions", None)
    ops = _parse(args["patch"])
    snapshots: list[tuple[pathlib.Path, bytes | None]] = []
    for op in ops:
        target = pathlib.Path(tc.cwd) / op["path"]
        try:
            snapshots.append((target, target.read_bytes() if target.is_file() else None))
        except OSError:
            snapshots.append((target, None))
    if permissions is not None:
        for op in ops:
            verdict = permissions.check_path(op["path"], write=True)
            if verdict.action != "allow":
                raise PermissionError(verdict.reason or "patch path denied")
    try:
        result = apply_patch(pathlib.Path(tc.cwd), args["patch"])
    except (PatchError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
        for target, original in snapshots:
            try:
                if original is None:
                    if target.exists():
                        target.unlink()
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(original)
            except OSError:
                pass
        raise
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
    permissions = getattr(tc, "permissions", None)
    mode = str(getattr(permissions, "mode", "workspace-write") or "workspace-write")
    base_argv = shell_argv(command)
    proc_argv = None
    if is_windows():
        enforced = False
    elif mode == "danger-full-access":
        # Explicit full-access mode must not be silently constrained by the
        # OS sandbox; the permission mode is the user's declared blast radius.
        proc_argv, enforced = base_argv, False
    else:
        policy = SandboxPolicy(
            writable=[cwd, "/private/tmp", "/tmp"],
            denied_reads=[str(home / name) for name in SENSITIVE_WRITE_DIRS],
        )
        proc_argv, enforced = build_sandbox_command(base_argv, policy, cwd)
    if proc_argv is None:
        # Windows: pass the command string through shell=True so embedded
        # quotes survive cmd.exe invocation.
        try:
            proc = run_shell(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
            stdout, stderr, returncode = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            return (f"{(exc.stdout or '')}{(exc.stderr or '')}\n[timeout after {timeout}s]"), True
    else:
        popen = subprocess.Popen(proc_argv, cwd=cwd, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True,
                                 start_new_session=(os.name != "nt"))
        try:
            stdout, stderr = popen.communicate(timeout=timeout)
            returncode = popen.returncode
        except subprocess.TimeoutExpired:
            if os.name != "nt":
                try:
                    os.killpg(os.getpgid(popen.pid), signal.SIGKILL)
                except OSError:
                    popen.kill()
            else:
                popen.kill()
            try:
                stdout, stderr = popen.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", ""
            return (f"{(stdout or '')}{(stderr or '')}\n[timeout after {timeout}s]"), True
    output = (stdout or "") + (stderr or "")
    if returncode != 0:
        output += f"\n[exit code {returncode}]"
    out_limit = _limit(tc, "shell_max_output_chars", DEFAULT_SHELL_MAX_OUTPUT_CHARS)
    if len(output) > out_limit:
        output = output[:out_limit] + f"\n...[truncated {len(output) - out_limit} chars]"
    if not enforced and mode != "danger-full-access" and not sandbox_available():
        output += "\n[sandbox: OS sandbox unavailable on this platform; policy gates only]"
    return output, returncode != 0


def glob_tool(tc, args):
    root = pathlib.Path(tc.cwd).resolve()
    pattern = str(args["pattern"])
    pure = pathlib.PurePosixPath(pattern.replace("\\", "/"))
    if pure.is_absolute() or ".." in pure.parts or pattern.startswith("~"):
        raise ValueError("glob pattern must be relative and stay inside the workspace")
    matches = []
    for path in sorted(root.glob(pattern)):
        try:
            resolved = path.resolve()
            resolved.relative_to(root)
        except (OSError, ValueError):
            continue
        if resolved.is_file():
            matches.append(resolved.relative_to(root).as_posix())
        if len(matches) >= MAX_RESULTS:
            break
    return "\n".join(matches) if matches else "(no matches)"


def grep_tool(tc, args):
    root = pathlib.Path(tc.cwd).resolve()
    raw_path = str(args.get("path") or ".")
    base = pathlib.Path(raw_path).expanduser()
    if not base.is_absolute():
        base = root / base
    base = base.resolve()
    _check_readable(tc, base)
    if base.is_file():
        files = [base]
    elif base.is_dir():
        skip = {".git", "node_modules", ".venv", "__pycache__"}
        files = [p for p in sorted(base.rglob("*")) if p.is_file()
                 and not any(part in skip for part in p.parts)
                 and p.stat().st_size < 2_000_000]
    else:
        raise FileNotFoundError(f"grep path not found: {raw_path}")
    try:
        pattern = re.compile(args["pattern"])
    except re.error as exc:
        raise ValueError(f"invalid regex: {exc}")
    hits = []
    for path in files:
        if is_sensitive_path(path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                try:
                    rel = path.resolve().relative_to(root).as_posix()
                except ValueError:
                    rel = str(path)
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
