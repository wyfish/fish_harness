"""Layered permission engine: hard guards + rule DSL + approval + guardian.

Hard guards (sensitive paths, workspace escape, read-only mode, destructive
shell patterns, sensitive shell references) are evaluated FIRST and can never
be overridden by allow rules. Rules then refine the soft baseline with
``deny > ask > allow`` precedence; an automatic fail-closed Guardian handles
``approval_policy="auto"``.
"""
from __future__ import annotations

import fnmatch
import pathlib
import re
from dataclasses import dataclass

MODES = ("read-only", "workspace-write", "danger-full-access")

DENY_SHELL_PATTERNS = ("mkfs", "dd if=", "shutdown", "reboot", "> /dev/sd", "chmod -R 777 /")
ASK_SHELL_PREFIXES = ("sudo ", "git push", "git reset --hard", "curl ", "wget ",
                      "chmod 777", "npm publish")

SENSITIVE_WRITE_DIRS = (".ssh", ".aws", ".gnupg", ".config")
SENSITIVE_READ_NAMES = ("id_rsa", "id_ed25519", "id_dsa", "authorized_keys", "credentials")
SENSITIVE_READ_SUFFIXES = (".pem", ".key", ".p12")
SENSITIVE_SHELL_MARKERS = (".ssh", ".aws", ".gnupg", "id_rsa", "id_ed25519", "id_dsa",
                           ".pem", ".key", ".p12", "authorized_keys", "/etc/shadow",
                           "/etc/sudoers")

WRITE_TOOLS = {"write_file", "edit_file", "apply_patch"}
_PATCH_PATH_RE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)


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


def shell_risk(command: str) -> tuple[list[str], list[str]]:
    """Return (deny_patterns, ask_patterns) matched by a shell command string."""
    c = " ".join(str(command or "").split())
    deny: list[str] = []
    ask: list[str] = []
    for pattern in DENY_SHELL_PATTERNS:
        if pattern in c:
            deny.append(pattern.strip())
    rm = re.search(r"\brm\b([^\n;&|]*)", c)
    if rm:
        args = rm.group(1)
        recursive = bool(re.search(r"(^|\s)-[A-Za-z]*r", args) or "--recursive" in args)
        force = bool(re.search(r"(^|\s)-[A-Za-z]*f", args) or "--force" in args)
        if recursive and force:
            ask.append("rm -rf")
        elif recursive:
            ask.append("rm -r")
    for prefix in ASK_SHELL_PREFIXES:
        if c.startswith(prefix) or f" {prefix}" in c:
            ask.append(prefix.strip())
    return deny, ask


def shell_touches_sensitive(command: str) -> bool:
    c = str(command or "").replace("\\", "/")
    return any(marker in c for marker in SENSITIVE_SHELL_MARKERS)


def patch_paths(patch_text: str) -> list[str]:
    return [match.group(1).strip() for match in _PATCH_PATH_RE.finditer(str(patch_text or ""))]


class Guardian:
    """Fail-closed rule-based auto reviewer (Codex Guardian analogue)."""

    SAFE_SHELL_PREFIXES = ("ls", "cat ", "echo", "pwd", "git status", "git diff", "git log",
                           "python", "pytest", "npm test", "rg ", "grep ", "find ")

    def review(self, tool: str, args: dict) -> Verdict:
        if tool == "shell":
            command = " ".join(str(args.get("command", "")).split())
            if not command:
                return Verdict("deny", "guardian: empty command")
            deny, ask = shell_risk(command)
            if deny or ask:
                return Verdict("deny", f"guardian: risky shell pattern '{(deny or ask)[0]}'")
            if command.startswith(self.SAFE_SHELL_PREFIXES) and "|" not in command and ";" not in command:
                return Verdict("allow", "guardian: safe shell prefix")
            return Verdict("deny", "guardian: unrecognized shell command")
        if tool in {"read_file", "glob", "grep", "write_file", "edit_file", "apply_patch"}:
            return Verdict("allow", "guardian: known workspace tool")
        return Verdict("deny", f"guardian: unknown tool '{tool}'")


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

    def _inside(self, target: pathlib.Path) -> bool:
        return target == self.root or self.root in target.parents

    def _sensitive_check(self, target: pathlib.Path) -> Verdict | None:
        home = pathlib.Path.home().resolve()
        try:
            rel = target.relative_to(home)
        except ValueError:
            return None
        parts = rel.parts
        if parts and parts[0] in SENSITIVE_WRITE_DIRS:
            return Verdict("deny", f"sensitive path: ~/{parts[0]}")
        if target.name in SENSITIVE_READ_NAMES or target.suffix in SENSITIVE_READ_SUFFIXES:
            return Verdict("deny", f"sensitive file: {target.name}")
        return None

    def check_path(self, path: str, write: bool = False) -> Verdict:
        if not path:
            return Verdict("allow")
        target = self._resolve(str(path))
        sensitive = self._sensitive_check(target)
        if sensitive:
            return sensitive
        if write and self.mode != "danger-full-access" and not self._inside(target):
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
        hard = self._hard_guards(tool_name, args, mutating)
        if hard is not None:
            return hard
        rule_verdict = self._match_rules(tool_name, args)
        verdict = rule_verdict if rule_verdict is not None else self._soft_baseline(tool_name, args)
        if verdict.action == "ask" and self.approval_policy == "auto":
            guardian = self.guardian.review(tool_name, args)
            return guardian if guardian.action == "deny" else Verdict("allow", "auto-approved by guardian")
        return verdict

    def _hard_guards(self, tool: str, args: dict, mutating: bool) -> Verdict | None:
        writes = mutating or tool in WRITE_TOOLS
        if "path" in args:
            target = self._resolve(str(args["path"]))
            sensitive = self._sensitive_check(target)
            if sensitive:
                return sensitive
            if writes and self.mode != "danger-full-access" and not self._inside(target):
                return Verdict("deny", "path escapes workspace")
        if tool == "shell":
            command = str(args.get("command", ""))
            if shell_touches_sensitive(command):
                return Verdict("deny", "shell command references a sensitive path")
            deny, _ = shell_risk(command)
            if deny:
                return Verdict("deny", f"forbidden shell pattern: {deny[0]}")
        if tool == "apply_patch":
            for rel in patch_paths(args.get("patch", "")):
                target = self._resolve(rel)
                sensitive = self._sensitive_check(target)
                if sensitive:
                    return sensitive
                if self.mode != "danger-full-access" and not self._inside(target):
                    return Verdict("deny", "path escapes workspace")
        if self.mode == "read-only" and (writes or tool == "shell"):
            return Verdict("deny", "read-only mode forbids mutating tools and shell")
        return None

    def _soft_baseline(self, tool: str, args: dict) -> Verdict:
        if self.mode == "danger-full-access":
            return Verdict("allow")
        if tool == "shell":
            _, ask = shell_risk(str(args.get("command", "")))
            if ask:
                return Verdict("ask", f"shell command requires approval: {ask[0]}")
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
