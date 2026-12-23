"""Tool registry and segmented execution pipeline.

Pipeline (DeepSeek Harness tool pipeline + Hermes cleaning):
validate -> tools/pre-execute waterfall -> permission decide -> approval ->
execute -> redact -> truncate -> tools/post-execute waterfall -> ToolOutcome.
Read-only calls in a round run concurrently; mutating calls stay serial.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .permissions import ApprovalGate, Verdict

SECRET_PATTERNS = (
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
     "[REDACTED PRIVATE KEY]"),
    (re.compile(r"(?m)^-----[^\n]*PRIVATE KEY[^\n]*-----$"), "[REDACTED PRIVATE KEY LINE]"),
    (re.compile(r"(?m)^(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*[0-9])[A-Za-z0-9+/]{40,}={0,2}\s*$"),
     "[REDACTED KEY MATERIAL]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{12,}"), "sk-REDACTED"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"), "gh-REDACTED"),
    (re.compile(r"AKIA[0-9A-Z]{12,}"), "AKIA-REDACTED"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password)\s*[=:]\s*\S+"), r"\1=REDACTED"),
)


class ToolDenied(Exception):
    pass


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def truncate(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    head_len = max(1, (limit * 2) // 3)
    tail_len = max(1, limit - head_len)
    omitted = len(text) - head_len - tail_len
    return text[:head_len] + f"\n...[truncated {omitted} chars]...\n" + text[-tail_len:]


@dataclass
class Tool:
    name: str
    description: str = ""
    parameters: dict = field(default_factory=dict)
    handler: object = None
    toolset: str = "core"
    read_only: bool = False
    requires_approval: bool = False


@dataclass
class ToolOutcome:
    tool_call_id: str
    name: str
    content: str = ""
    is_error: bool = False


@dataclass
class ToolContext:
    cwd: object
    kernel: object = None
    permissions: object = None
    config: dict = field(default_factory=dict)
    approve: object = None
    hooks: object = None
    thread: object = None
    extra: dict = field(default_factory=dict)


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool) -> Tool:
        if isinstance(tool, dict):
            known = {k: tool[k] for k in ("name", "description", "parameters", "handler",
                                          "toolset", "read_only", "requires_approval") if k in tool}
            tool = Tool(**known)
        if not tool.name:
            raise ValueError("tool requires a name")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def remove(self, name: str) -> bool:
        return self._tools.pop(name, None) is not None

    def filter_keep(self, keep) -> list[str]:
        removed = []
        for name in list(self._tools):
            try:
                keep_it = keep(self._tools[name])
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                keep_it = False
            if not keep_it:
                del self._tools[name]
                removed.append(name)
        return removed

    def schemas(self, toolsets: set | None = None, denied: set | None = None) -> list[dict]:
        out = []
        for name in self.names():
            tool = self._tools[name]
            if toolsets is not None and tool.toolset not in toolsets:
                continue
            if denied and name in denied:
                continue
            out.append({"name": tool.name, "description": tool.description,
                        "parameters": tool.parameters,
                        "toolset": tool.toolset, "read_only": tool.read_only})
        return out


class ToolPipeline:
    def __init__(self, kernel, registry: ToolRegistry, tool_ctx: ToolContext):
        self.kernel = kernel
        self.registry = registry
        self.tool_ctx = tool_ctx
        self.permissions = tool_ctx.permissions
        self.config = tool_ctx.config if tool_ctx.config is not None else {}

    def _error(self, call, message: str) -> ToolOutcome:
        return ToolOutcome(call.id, call.name, message, True)

    def run(self, tc: ToolContext, call) -> ToolOutcome:
        tool = self.registry.get(call.name)
        if tool is None:
            return self._error(call, f"unknown tool: {call.name}")
        if call.arguments is not None and not isinstance(call.arguments, dict):
            return self._error(call, "invalid tool arguments: expected a JSON object")
        args = dict(call.arguments or {})
        required = (tool.parameters or {}).get("required") or []
        for key in required:
            if key not in args:
                return self._error(call, f"missing required argument: {key}")

        if self.kernel is not None:
            try:
                rewritten = self.kernel.waterfall("tools/pre-execute", args, tool=call.name, tool_ctx=tc)
                if isinstance(rewritten, dict):
                    args = rewritten
            except ToolDenied as exc:
                return self._error(call, f"denied: {exc}")
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:  # middleware failure fails closed
                return self._error(call, f"denied: pre-execute middleware error: {exc}")

        if self.permissions is not None:
            verdict = self.permissions.decide(call.name, args, mutating=not tool.read_only)
        else:
            verdict = Verdict("allow")
        if verdict.action == "allow" and getattr(tool, "requires_approval", False):
            verdict = Verdict("ask", f"tool '{call.name}' requires approval")
        if verdict.action != "allow":
            gate = ApprovalGate(tc.approve)
            approval = gate.check(call.name, args, verdict)
            if not approval.allowed:
                return self._error(call, f"denied: {approval.reason or verdict.reason}")

        try:
            result = tool.handler(tc, args) if tool.handler else ""
            if isinstance(result, tuple):
                content, is_error = result
            else:
                content, is_error = result, False
            content = "" if content is None else str(content)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            content, is_error = f"{type(exc).__name__}: {exc}", True

        content = redact(content)
        threshold = int(self.config.get("artifact_threshold_chars", 0) or 0)
        directory = self.config.get("artifact_dir")
        if (not is_error and threshold > 0 and self.config.get("spill_tool_outputs")
                and directory and len(content) > threshold):
            try:
                import pathlib as _pathlib
                import re as _re
                safe_id = _re.sub(r"[^A-Za-z0-9._-]", "_", str(call.id or "call"))[:80] or "call"
                path = _pathlib.Path(directory)
                path.mkdir(parents=True, exist_ok=True)
                artifact = path / f"{safe_id}.txt"
                artifact.write_text(content, encoding="utf-8")
                try:
                    import os as _os
                    _os.chmod(artifact, 0o600)
                except OSError:
                    pass
                head_chars = max(0, int(self.config.get("artifact_head_chars", 1500) or 0))
                head = content[:head_chars]
                content = (head + f"\n[output saved to {artifact} ({len(content)} chars); "
                           "use read_file to inspect]")
            except OSError:
                pass
        content = truncate(content, int(self.config.get("max_output_chars", 12000)))
        if self.kernel is not None:
            try:
                post = self.kernel.waterfall("tools/post-execute", content, tool=call.name,
                                             tool_ctx=tc, is_error=is_error)
                if isinstance(post, str):
                    content = post
            except ToolDenied as exc:
                return self._error(call, f"denied: {exc}")
        return ToolOutcome(call.id, call.name, content, bool(is_error))

    def run_round(self, tc: ToolContext, calls) -> list[ToolOutcome]:
        results: list[ToolOutcome | None] = [None] * len(calls)
        parallel = [i for i, c in enumerate(calls)
                    if (self.registry.get(c.name) is not None and self.registry.get(c.name).read_only)]
        serial = [i for i, c in enumerate(calls) if i not in parallel]
        if parallel:
            with ThreadPoolExecutor(max_workers=min(8, len(parallel))) as pool:
                futures = {i: pool.submit(self._safe_run, tc, calls[i]) for i in parallel}
                for i, future in futures.items():
                    try:
                        results[i] = future.result()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:  # isolate unexpected tool failures
                        results[i] = self._error(calls[i], f"{type(exc).__name__}: {exc}")
        for i in serial:
            results[i] = self._safe_run(tc, calls[i])
        return [r for r in results if r is not None]

    def _safe_run(self, tc: ToolContext, call) -> ToolOutcome:
        try:
            return self.run(tc, call)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:  # never let a tool bug kill the engine thread
            return self._error(call, f"{type(exc).__name__}: {exc}")
