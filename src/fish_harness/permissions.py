"""Layered permission engine: modes + rule DSL + approval + guardian.

Combines Claude Code's harness-enforced permission rules (deny > ask > allow),
Codex's sandbox modes (read-only / workspace-write / danger-full-access) and
an automatic fail-closed Guardian reviewer for ``approval_policy="auto"``.
"""
from __future__ import annotations

import fnmatch
import pathlib
from dataclasses import dataclass

MODES = ("read-only", "workspace-write", "danger-full-access")

DENY_SHELL_PATTERNS = ("mkfs", "dd if=", "shutdown", "reboot", "> /dev/sd", "chmod -R 777 /")
ASK_SHELL_PATTERNS = ("rm -rf", "rm -fr", "sudo ", "git push", "git reset --hard", "curl ", "wget ",
                      "chmod 777", "npm publish", "pip install --user")

SENSITIVE_WRITE_DIRS = (".ssh", ".aws", ".gnupg", ".config")
SENSITIVE_READ_NAMES = ("id_rsa", "id_ed25519", "id_dsa", "authorized_keys", "credentials")
SENSITIVE_READ_SUFFIXES = (".pem", ".key", ".p12")

WRITE_TOOLS = {"write_file", "edit_file", "apply_patch"}


@dataclass
class Verdict:
    action: str = "allow"
    reason: str = ""
    rule: str | None = None


@dataclass
class Approved:
    allowed: bool
    reason: str = ""


@dataclass
class ApprovalRequest:
    tool: str
    args: dict
    reason: str


class Guardian:
    """Fail-closed rule-based auto reviewer (Codex Guardian analogue)."""

    SAFE_SHELL_PREFIXES = ("ls", "cat ", "echo", "pwd", "git status", "git diff", "git log",
                           "python", "pytest", "npm test", "rg ", "grep ", "find ")

    def review(self, tool: str, args: dict) -> Verdict:
        if tool == "shell":
            command = str(args.get("command", "")).strip()
            if not command:
                return Verdict("deny", "guardian: empty command")
            for pattern in DENY_SHELL_PATTERNS + ASK_SHELL_PATTERNS:
                if pattern in command:
                    return Verdict("deny", f"guardian: risky shell pattern '{pattern.strip()}'")
            if command.startswith(self.SAFE_SHELL_PREFIXES) and "|" not in command and ";" not in command:
                return Verdict("allow", "guardian: safe shell prefix")
            return Verdict("deny", "guardian: unrecognized shell command")
        if tool in {"read_file", "glob", "grep", "write_file", "edit_file", "apply_patch"}:
            return Verdict("allow", "guardian: known workspace tool")
        return Verdict("deny", f"guardian: unknown tool '{tool}'")


class Permissions:
    """Placeholder to keep module-level typing import simple."""


class PermissionEngine:
    def __init__(self, mode: str = "workspace-write", root=".", rules=None,
                 approval_policy: str = "on-request"):
        if mode not in MODES:
            raise ValueError(f"unknown permission mode: {mode}")
        self.mode = mode
        self.root = pathlib.Path(root).resolve()
        self.rules = [dict(rule) for rule in (rules or [])]
        self.approval_policy = approval_policy
        self.guardian = Guardian()

    # -- paths ------------------------------------------------------------
    def _resolve(self, path: str) -> pathlib.Path:
        candidate = pathlib.Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate
        return candidate.resolve()

    def _sensitive(self, target: pathlib.Path, write: bool) -> Verdict | None:
        home = pathlib.Path.home().resolve()
        try:
            rel = target.relative_to(home)
        except ValueError:
            return None
        parts = rel.parts
        if parts and parts[0] in SENSITIVE_WRITE_DIRS and (write or parts[0] in SENSITIVE_WRITE_DIRS):
            return Verdict("deny", f"sensitive path: ~/{parts[0]}")
        if not write and target.name in SENSITIVE_READ_NAMES or target.suffix in SENSITIVE_READ_SUFFIXES:
            return Verdict("deny", f"sensitive file: {target.name}")
        return None

    def check_path(self, path: str, write: bool = False) -> Verdict:
        if not path:
            return Verdict("allow")
        target = self._resolve(str(path))
        sensitive = self._sensitive(target, write)
        if sensitive:
            return sensitive
        inside = target == self.root or self.root in target.parents
        if write and self.mode != "danger-full-access" and not inside:
            return Verdict("deny", "path escapes workspace")
        return Verdict("allow")

    # -- rules ------------------------------------------------------------
    def _rule_matches(self, rule: dict, tool: str, args: dict) -> bool:
        if not fnmatch.fnmatchcase(tool, str(rule.get("tool", "*"))):
            return False
        pattern = rule.get("pattern")
        if not pattern:
            return True
        target = str(args.get("command") or args.get("path") or "")
        return fnmatch.fnmatchcase(target, str(pattern)) or target.startswith(str(pattern).rstrip("*"))

    def _match_rules(self, tool: str, args: dict) -> Verdict | None:
        for action in ("deny", "ask", "allow"):
            for rule in self.rules:
                if rule.get("action") == action and self._rule_matches(rule, tool, args):
                    return Verdict(action, f"rule {action}: {rule.get('tool')}:{rule.get('pattern', '*')}",
                                   f"{rule.get('tool')}:{rule.get('pattern', '*')}")
        return None

    # -- decision ---------------------------------------------------------
    def decide(self, tool_name: str, args: dict, *, mutating: bool = False) -> Verdict:
        args = args or {}
        rule_verdict = self._match_rules(tool_name, args)
        if rule_verdict is not None:
            verdict = rule_verdict
        else:
            verdict = self._baseline(tool_name, args, mutating)
        if verdict.action == "ask" and self.approval_policy == "auto":
            guardian = self.guardian.review(tool_name, args)
            return guardian if guardian.action == "deny" else Verdict("allow", "auto-approved by guardian")
        return verdict

    def _baseline(self, tool: str, args: dict, mutating: bool) -> Verdict:
        if "path" in args:
            path_verdict = self.check_path(str(args["path"]), write=mutating or tool in WRITE_TOOLS)
            if path_verdict.action == "deny":
                return path_verdict
        if self.mode == "read-only":
            if mutating or tool in WRITE_TOOLS or tool == "shell":
                return Verdict("deny", "read-only mode forbids mutating tools and shell")
            return Verdict("allow")
        if self.mode == "danger-full-access":
            return Verdict("allow")
        # workspace-write
        if tool == "shell":
            command = str(args.get("command", ""))
            for pattern in DENY_SHELL_PATTERNS:
                if pattern in command:
                    return Verdict("deny", f"forbidden shell pattern: {pattern.strip()}")
            for pattern in ASK_SHELL_PATTERNS:
                if pattern in command:
                    return Verdict("ask", f"shell command requires approval: {pattern.strip()}")
            return Verdict("allow")
        if mutating or tool in WRITE_TOOLS:
            if "path" in args:
                return self.check_path(str(args["path"]), write=True)
        return Verdict("allow")


class ApprovalGate:
    def __init__(self, handler=None):
        self.handler = handler

    def check(self, tool: str, args: dict, verdict: Verdict) -> Approved:
        if verdict.action == "allow":
            return Approved(True)
        if verdict.action == "deny":
            return Approved(False, verdict.reason)
        if self.handler is None:
            return Approved(False, "approval required but no interactive approver is available")
        request = ApprovalRequest(tool=tool, args=dict(args or {}), reason=verdict.reason)
        try:
            ok = bool(self.handler(request))
        except Exception:
            ok = False
        return Approved(ok, "" if ok else "approval denied by user")
