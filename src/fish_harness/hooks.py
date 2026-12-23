"""Lifecycle hooks: command hooks + in-process handlers.

Events follow the Claude Code / Hermes lifecycle matrix: session_start,
user_prompt_submit, pre_tool_use, post_tool_use, pre_compact, stop,
subagent_start, subagent_stop. Command hooks receive a JSON payload on stdin;
exit code 2 blocks; stdout JSON may return
``{"decision": "block"|"approve"|"continue", "reason": ..., "context": ...,
"modified_args": {...}}``.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
from dataclasses import dataclass, field

from .kernel import Disposable
from .platform_utils import run_shell


@dataclass
class HookResult:
    blocked: bool = False
    reason: str = ""
    context: str = ""
    modified_args: dict | None = None


class HookRunner:
    EVENTS = ("session_start", "user_prompt_submit", "pre_tool_use", "post_tool_use",
              "pre_compact", "post_compact", "stop", "subagent_start", "subagent_stop")

    def __init__(self, config=None, cwd=".", project_root=None, allow_project_hooks: bool = True):
        self.config = config or {}
        self.cwd = pathlib.Path(cwd)
        self.project_root = pathlib.Path(project_root) if project_root else self.cwd
        self.allow_project_hooks = bool(allow_project_hooks)
        policy = str(self.config.get("hook_failure_policy") or "warn").lower()
        self.failure_policy = policy if policy in ("warn", "ignore", "block") else "warn"
        self._handlers: dict[str, list] = {}
        self.matcher_errors: list[str] = []
        self.specs: list[dict] = []
        for spec in self.config.get("hooks") or []:
            if isinstance(spec, dict):
                self.specs.append(spec)
        project_hooks = self.project_root / ".fish_harness" / "hooks.json"
        if self.allow_project_hooks and project_hooks.is_file():
            try:
                data = json.loads(project_hooks.read_text())
                for spec in data.get("hooks") or []:
                    if isinstance(spec, dict):
                        self.specs.append(spec)
            except (OSError, ValueError):
                pass

    def on(self, event: str, handler) -> Disposable:
        bucket = self._handlers.setdefault(event, [])
        bucket.append(handler)

        def _remove():
            if handler in bucket:
                bucket.remove(handler)

        return Disposable(_remove)

    @staticmethod
    def _matcher_text(data: dict) -> str:
        parts = []
        for key in ("tool", "name", "command", "path", "file_path", "text", "goal", "role",
                    "session_id"):
            value = data.get(key)
            if value not in (None, ""):
                parts.append(str(value))
        args = data.get("args")
        if args not in (None, "", {}, []):
            try:
                parts.append(json.dumps(args, ensure_ascii=False, sort_keys=True, default=str))
            except (TypeError, ValueError):
                parts.append(str(args))
        for key in ("content", "summary"):
            if data.get(key):
                parts.append(str(data[key])[:2000])
        return "\n".join(parts)

    def _matches(self, spec: dict, data: dict) -> bool:
        matcher = spec.get("matcher")
        if matcher in (None, ""):
            return True
        try:
            if isinstance(matcher, dict):
                for key, pattern in matcher.items():
                    value = data.get(key)
                    if value is None and isinstance(data.get("args"), dict):
                        value = data["args"].get(key)
                    if not re.search(str(pattern), str(value if value is not None else "")):
                        return False
                return True
            return bool(re.search(str(matcher), self._matcher_text(data)))
        except re.error as exc:
            self.matcher_errors.append(f"invalid hook matcher {matcher!r}: {exc}")
            return False

    def _on_failure(self, spec: dict, message: str, result: "HookResult",
                    reasons: list[str]) -> None:
        policy = str(spec.get("on_error") or self.failure_policy or "warn").lower()
        if policy == "ignore":
            return
        reasons.append(message)
        if policy == "block":
            result.blocked = True

    def run(self, event: str, payload: dict | None = None) -> HookResult:
        data = dict(payload or {})
        data["event"] = event
        data.setdefault("cwd", str(self.cwd))
        result = HookResult()
        reasons: list[str] = []
        contexts: list[str] = []

        for handler in list(self._handlers.get(event, ())):
            try:
                outcome = handler(data)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                policy = str(self.failure_policy or "warn").lower()
                if policy != "ignore":
                    reasons.append(f"handler error: {exc}")
                    if policy == "block":
                        result.blocked = True
                continue
            if isinstance(outcome, HookResult):
                self._merge(result, outcome, reasons, contexts)

        for spec in self.specs:
            if spec.get("event") != event or not spec.get("command"):
                continue
            if not self._matches(spec, data):
                continue
            try:
                timeout = float(spec.get("timeout", 10))
            except (TypeError, ValueError):
                timeout = 10.0
            timeout = max(1.0, min(timeout, 300.0))
            try:
                proc = run_shell(str(spec["command"]),
                                 input=json.dumps(data, ensure_ascii=False),
                                 capture_output=True, text=True, timeout=timeout,
                                 cwd=str(self.cwd))
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                self._on_failure(spec, f"hook error: {exc}", result, reasons)
                continue
            if proc.returncode == 2:
                result.blocked = True
                reasons.append((proc.stderr or proc.stdout or "blocked by hook").strip()[:400])
                continue
            if proc.returncode != 0:
                self._on_failure(
                    spec, f"hook error (exit {proc.returncode}): {(proc.stderr or '').strip()[:200]}",
                    result, reasons)
                continue
            out = (proc.stdout or "").strip()
            if not out:
                continue
            try:
                decision = json.loads(out)
            except ValueError:
                contexts.append(out[:1000])
                continue
            if isinstance(decision, dict):
                self._merge(result, self._from_decision(decision), reasons, contexts)

        result.context = "\n".join(c for c in contexts if c)
        reason = "; ".join(r for r in reasons if r)
        result.reason = reason
        return result

    @staticmethod
    def _from_decision(decision: dict) -> HookResult:
        blocked = decision.get("decision") == "block"
        return HookResult(blocked=blocked, reason=str(decision.get("reason", "")),
                          context=str(decision.get("context", "")),
                          modified_args=decision.get("modified_args")
                          if isinstance(decision.get("modified_args"), dict) else None)

    @staticmethod
    def _merge(result: HookResult, outcome: HookResult, reasons: list, contexts: list) -> None:
        if outcome.blocked:
            result.blocked = True
            if outcome.reason:
                reasons.append(outcome.reason)
        elif outcome.reason:
            reasons.append(outcome.reason)
        if outcome.context:
            contexts.append(outcome.context)
        if outcome.modified_args:
            result.modified_args = dict(outcome.modified_args)
