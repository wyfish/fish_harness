"""Layered permission engine: hard guards + rule DSL + approval + guardian.

Hard guards (sensitive paths, workspace escape, read-only mode, destructive
shell patterns, sensitive shell references) are evaluated FIRST and can never
be overridden by allow rules. Rules then refine the soft baseline with
``deny > ask > allow`` precedence; an automatic fail-closed Guardian handles
``approval_policy="auto"``.
"""
from __future__ import annotations

import fnmatch
import glob as globlib
import ipaddress
import os
import pathlib
import re
import shlex
import socket
import urllib.parse
from dataclasses import dataclass

MODES = ("read-only", "workspace-write", "danger-full-access")

DENY_SHELL_PATTERNS = ("mkfs", "dd if=", "shutdown", "reboot", "> /dev/sd", "chmod -R 777 /")
ASK_SHELL_PREFIXES = ("sudo ", "git push", "git reset --hard", "curl ", "wget ",
                      "chmod 777", "npm publish")

SENSITIVE_WRITE_DIRS = (".ssh", ".aws", ".gnupg", ".config", ".fish_harness", ".hermes",
                        ".docker", ".kube")
SENSITIVE_READ_NAMES = ("id_rsa", "id_ed25519", "id_dsa", "authorized_keys", "credentials",
                        "credentials.json", "app_credentials.json",
                        "messaging_credentials.json", "secrets.json", ".env", ".netrc")
SENSITIVE_READ_SUFFIXES = (".pem", ".key", ".p12")
SENSITIVE_SHELL_MARKERS = (".ssh", ".aws", ".gnupg", ".fish_harness", ".hermes",
                           "id_rsa", "id_ed25519", "id_dsa", ".pem", ".key", ".p12",
                           "authorized_keys", "/etc/shadow", "/etc/sudoers",
                           "app_credentials.json", "messaging_credentials.json",
                           "credentials.json", "secrets.json", ".env", ".netrc")
GLOBAL_SENSITIVE_PATHS = ("/etc/shadow", "/etc/gshadow", "/etc/sudoers")

_MUTATING_SHELL_WORDS = (
    "rm", "rmdir", "mv", "cp", "mkdir", "touch", "chmod", "chown", "ln", "tee",
    "truncate", "install", "dd", "patch", "sed -i", "git ", "python", "node",
    "perl", "ruby", "php", "bash", "sh ", "zsh", "curl", "wget", "npm ", "pip ",
    "fish ", "cargo ", "make", "go ",
)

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


def _name_sensitive(name: str) -> bool:
    name = str(name or "").lower()
    if name in SENSITIVE_READ_NAMES or name.startswith(".env."):
        return True
    if name.endswith(".json") and ("credential" in name or "secret" in name or "token" in name):
        return True
    return pathlib.Path(name).suffix in SENSITIVE_READ_SUFFIXES


def is_sensitive_path(target: pathlib.Path, home: pathlib.Path | None = None) -> bool:
    """True when a resolved path touches a sensitive directory or secret file."""
    home = (home or pathlib.Path.home()).resolve()
    try:
        resolved = target.resolve()
    except OSError:
        resolved = target
    for candidate in (str(target), str(resolved)):
        normalized = candidate[8:] if candidate.startswith("/private/") else candidate
        if any(normalized == marker or normalized.startswith(marker + "/")
               for marker in GLOBAL_SENSITIVE_PATHS):
            return True
    # Any component matching a sensitive dir (not only under $HOME) so file
    # tools agree with the shell guard (e.g. /home/other/.ssh/config).
    if any(part in SENSITIVE_WRITE_DIRS for part in resolved.parts):
        return True
    if _name_sensitive(resolved.name):
        return True
    try:
        rel = resolved.relative_to(home)
    except ValueError:
        return False
    parts = rel.parts
    return bool(parts and parts[0] in SENSITIVE_WRITE_DIRS)


def shell_looks_mutating(command: str) -> bool:
    """Conservative heuristic: does this shell command likely write files/modules?"""
    text = str(command or "")
    if re.search(r"(?:^|[^>])>{1,2}\s*(?!&?\d|/dev/null)", text):
        return True
    lowered = text.lower()
    for word in _MUTATING_SHELL_WORDS:
        if word.strip() and (word in lowered if word.endswith(" ") else re.search(rf"\b{re.escape(word)}\b", lowered)):
            return True
    return False


def validate_outbound_url(url: str, *, allow_loopback_http: bool = True,
                          require_https_remote: bool = True) -> str:
    """Validate a user-supplied outbound base URL (SSRF / scheme guard).

    Loopback HTTP is allowed for local development; remote hosts must use
    HTTPS and may not be private/link-local/loopback literal addresses.
    """
    raw = str(url or "").strip()
    if not raw:
        raise ValueError("URL is required")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must be http(s) with a host")
    host = parsed.hostname.lower().strip("[]").rstrip(".")
    loopback = host in ("localhost", "127.0.0.1", "::1", "0:0:0:0:0:0:0:1")

    def _forbidden(address) -> bool:
        return bool(address.is_private or address.is_loopback or address.is_link_local
                    or address.is_multicast or address.is_reserved or address.is_unspecified)

    if not loopback:
        address = None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            # inet_aton handles decimal/octal/hex IPv4 forms (2130706433, 0177.0.0.1).
            if re.fullmatch(r"[\d.]+", host) or host.lower().startswith("0x"):
                try:
                    address = ipaddress.IPv4Address(socket.inet_aton(host))
                except OSError:
                    address = None
            if address is None:
                try:
                    if re.fullmatch(r"\d+", host):
                        address = ipaddress.ip_address(int(host))
                    elif re.fullmatch(r"0[xX][0-9a-fA-F]+", host):
                        address = ipaddress.ip_address(int(host, 16))
                except ValueError:
                    address = None
        if address is not None:
            if _forbidden(address):
                raise ValueError("URL host is a private/link-local address")
        else:
            if host.endswith(".local") or host in ("localhost",):
                raise ValueError("URL host is a local hostname")
            # Best-effort DNS check: reject hostnames that resolve to private ranges.
            try:
                infos = socket.getaddrinfo(host, None)
            except OSError:
                infos = []
            for info in infos:
                try:
                    resolved = ipaddress.ip_address(str(info[4][0]).split("%")[0])
                except (ValueError, IndexError):
                    continue
                if _forbidden(resolved):
                    raise ValueError("URL host resolves to a private/link-local address")
    if parsed.scheme == "http":
        if not (loopback and allow_loopback_http):
            if require_https_remote:
                raise ValueError("remote URLs must use https")
    return raw


def _expand_home_token(token: str, home: pathlib.Path) -> str:
    token = token.replace("${HOME}", str(home)).replace("$HOME", str(home))
    if token == "~" or token.startswith("~/"):
        token = str(home) + token[1:]
    return token


def _expand_braces(text: str) -> list[str]:
    match = re.search(r"\{([^{}]*)\}", text)
    if not match:
        return [text]
    parts = match.group(1).split(",")[:8]
    variants: list[str] = []
    for part in parts:
        variants.extend(_expand_braces(text[:match.start()] + part + text[match.end():]))
    return variants[:16]


def _normalize_shell(command: str, home: pathlib.Path) -> str:
    """Static shell normalization: trivial command substitution + variable assignment."""
    cmd = str(command or "")
    cmd = re.sub(r"\$\(\s*echo\s+([^()]+?)\s*\)",
                 lambda m: m.group(1).strip().strip("'\""), cmd)
    cmd = re.sub(r"`\s*echo\s+([^`]+?)\s*`",
                 lambda m: m.group(1).strip().strip("'\""), cmd)
    env: dict[str, str] = {"HOME": str(home)}
    for match in re.finditer(r"(?:^|[;&|\s])([A-Za-z_][A-Za-z0-9_]*)=([^\s;&|]+)", cmd):
        env[match.group(1)] = match.group(2).strip("'\"")
    for _ in range(3):
        changed = False
        for name, value in env.items():
            for pattern in (f"${{{name}}}", f"${name}"):
                if pattern in cmd:
                    cmd = cmd.replace(pattern, value)
                    changed = True
        if not changed:
            break
    return cmd


def shell_touches_sensitive(command: str, home: pathlib.Path | None = None,
                            cwd: pathlib.Path | None = None) -> bool:
    """Resolve shell path tokens (with ~/$HOME, variables, braces and globs) before judging."""
    home = (home or pathlib.Path.home()).resolve()
    raw = str(command or "")
    if any(marker in raw.replace("\\", "/") for marker in SENSITIVE_SHELL_MARKERS):
        return True
    workdir = pathlib.Path(cwd or ".")
    normalized = _normalize_shell(raw, home)
    # Unresolved dynamic expansion near home/sensitive hints fails closed.
    if ("$(" in normalized or "`" in normalized) and (
            "~" in normalized or "HOME" in normalized or "ssh" in normalized.lower()):
        return True
    probes = []
    for name in SENSITIVE_WRITE_DIRS:
        probes.append(str(home / name))
        for fname in SENSITIVE_READ_NAMES:
            probes.append(str(home / name / fname))
    for fname in SENSITIVE_READ_NAMES:
        probes.append(str(home / fname))
    for variant in _expand_braces(normalized):
        if any(marker in variant.replace("\\", "/") for marker in SENSITIVE_SHELL_MARKERS):
            return True
        segment_dir = workdir
        for segment in re.split(r"&&|\|\||[;|]", variant):
            try:
                tokens = shlex.split(segment)
            except ValueError:
                tokens = segment.split()
            if not tokens:
                continue
            if tokens[0] == "cd":
                raw_target = _expand_home_token(tokens[1] if len(tokens) > 1 else "~", home)
                if os.path.isabs(raw_target):
                    segment_dir = pathlib.Path(raw_target)
                else:
                    segment_dir = pathlib.Path(os.path.normpath(str(segment_dir / raw_target)))
                continue
            for token in tokens:
                for part in re.split(r"[=:,]", token):
                    if not part or part.startswith("-"):
                        continue
                    expanded = _expand_home_token(part, home)
                    has_glob = any(ch in expanded for ch in "*?[")
                    if has_glob:
                        if "**" in expanded or expanded.rstrip("/") in ("", "/", "/*"):
                            return True  # recursive/root glob: fail closed (DoS-safe)
                        absolute = expanded if os.path.isabs(expanded) else str(segment_dir / expanded)
                        try:
                            matches = globlib.glob(absolute, recursive=True)
                        except (OSError, re.error):
                            matches = []
                        for match in matches:
                            if is_sensitive_path(pathlib.Path(match), home):
                                return True
                        if any(fnmatch.fnmatch(probe, absolute) for probe in probes):
                            return True
                    else:
                        target = pathlib.Path(expanded)
                        if not target.is_absolute():
                            target = segment_dir / target
                        if is_sensitive_path(target, home):
                            return True
    return False


def patch_paths(patch_text: str) -> list[str]:
    return [match.group(1).strip() for match in _PATCH_PATH_RE.finditer(str(patch_text or ""))]


class Guardian:
    """Fail-closed rule-based auto reviewer (Codex Guardian analogue)."""

    SAFE_SHELL_COMMANDS = ("ls", "cat", "echo", "pwd", "pytest")
    SAFE_SHELL_PREFIXES = ("git status", "git diff", "git log", "npm test",
                           "rg ", "grep ", "find ")

    def review(self, tool: str, args: dict) -> Verdict:
        if tool == "shell":
            command = " ".join(str(args.get("command", "")).split())
            if not command:
                return Verdict("deny", "guardian: empty command")
            if re.search(r"(?:&&|\|\||[;\n|`]|\$\()", command):
                return Verdict("deny", "guardian: compound shell command not auto-approved")
            if re.search(r"(?:^|[^>])>{1,2}\s*(?!&?\d|/dev/null)", command):
                return Verdict("deny", "guardian: shell redirection not auto-approved")
            deny, ask = shell_risk(command)
            if deny or ask:
                return Verdict("deny", f"guardian: risky shell pattern '{(deny or ask)[0]}'")
            first = command.split()[0]
            if first == "find" and re.search(r"\s-(?:exec|execdir|delete|ok)\b", command):
                return Verdict("deny", "guardian: find with side effects not auto-approved")
            if first in self.SAFE_SHELL_COMMANDS:
                return Verdict("allow", "guardian: safe shell command")
            for prefix in self.SAFE_SHELL_PREFIXES:
                if prefix.endswith(" "):
                    if command.startswith(prefix):
                        return Verdict("allow", "guardian: safe shell prefix")
                elif command == prefix or command.startswith(prefix + " "):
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
        if not is_sensitive_path(target):
            return None
        return Verdict("deny", f"sensitive path: {target}")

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
        text = str(pattern)
        if any(ch in text for ch in "*?["):
            return fnmatch.fnmatchcase(target, text)
        if text.endswith("/") or text.endswith(os.sep):
            return target == text.rstrip("/") or target.startswith(text)
        return target == text or target.startswith(text + " ")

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
        if verdict.action == "ask":
            if self.approval_policy == "auto":
                guardian = self.guardian.review(tool_name, args)
                return guardian if guardian.action == "deny" else Verdict("allow", "auto-approved by guardian")
            if self.approval_policy == "never":
                return Verdict("deny",
                               f"approval policy 'never': {verdict.reason or 'approval required'}")
        return verdict

    def _hard_guards(self, tool: str, args: dict, mutating: bool) -> Verdict | None:
        writes = mutating or tool in WRITE_TOOLS
        # connector_request's "path" is a URL path, not a filesystem path.
        if "path" in args and tool != "connector_request":
            target = self._resolve(str(args["path"]))
            sensitive = self._sensitive_check(target)
            if sensitive:
                return sensitive
            if writes and self.mode != "danger-full-access" and not self._inside(target):
                return Verdict("deny", "path escapes workspace")
        if tool == "shell":
            command = str(args.get("command", ""))
            if shell_touches_sensitive(command, cwd=self.root):
                return Verdict("deny", "shell command references a sensitive path")
            deny, _ = shell_risk(command)
            if deny:
                return Verdict("deny", f"forbidden shell pattern: {deny[0]}")
            if writes and self.mode == "workspace-write" and shell_looks_mutating(command):
                try:
                    from .sandbox import sandbox_available
                    sandboxed = sandbox_available()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    sandboxed = False
                if not sandboxed:
                    return Verdict("ask", "mutating shell command needs approval without an OS sandbox")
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            ok = False
        return Approved(ok, "" if ok else "approval denied by user")
