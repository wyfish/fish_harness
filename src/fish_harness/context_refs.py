"""Hermes-style context reference expansion (``@file`` / ``@folder`` /
``@image`` / ``@link``) for composer attachments and typed references.

Expansion happens in the agent loop before the provider call so the model sees
the referenced content while the original reference line remains visible in the
session log.  File references are confined to the workspace root, deny common
credential paths, skip binary files and obey per-item/total character budgets.
Link references validate the scheme and refuse loopback/private targets before
fetching.
"""
from __future__ import annotations

import ipaddress
import itertools
import pathlib
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

_LINE_REF_RE = re.compile(r"^@(file|folder|image|link):(.+?)\s*$")
_DENY_DIRS = {".ssh", ".aws", ".gnupg", ".kube", ".git"}
_DENY_NAMES = {
    ".netrc", "id_rsa", "id_ed25519", "id_ecdsa", "credentials",
    "credentials.json", "secrets.json", "cookie", "cookies.txt",
    ".env", "app_credentials.json", "messaging_credentials.json",
}
_DENY_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}
_LIST_SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".hermes",
              ".DS_Store", "dist", "build", "coverage"}


@dataclass
class ContextExpansion:
    expanded: str
    references: list = field(default_factory=list)
    skipped: list = field(default_factory=list)


def _is_sensitive(path: pathlib.Path) -> bool:
    parts = [part.lower() for part in path.parts]
    if any(part in _DENY_DIRS for part in parts):
        return True
    # Reuse the permission engine's hard-guard list so @file/@image cannot read
    # credential stores the tool layer already refuses.
    try:
        from .permissions import is_sensitive_path
        if is_sensitive_path(path):
            return True
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass
    name = path.name.lower()
    if name in _DENY_NAMES or name == ".env" or name.startswith(".env."):
        return True
    if any(name.endswith(suffix) for suffix in _DENY_SUFFIXES):
        return True
    if "secret" in name or "token" in name or "password" in name:
        return True
    return False


def _resolve_inside(target: str, root: pathlib.Path) -> pathlib.Path | None:
    try:
        candidate = pathlib.Path(target).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        resolved = candidate.resolve()
        resolved.relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    return resolved


def _is_private_host(host: str) -> bool:
    host = (host or "").strip().lower().strip("[]")
    if not host:
        return True
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return True
    try:
        address = ipaddress.ip_address(host)
        return bool(address.is_private or address.is_loopback or address.is_link_local
                    or address.is_multicast or address.is_reserved or address.is_unspecified)
    except ValueError:
        pass
    # Resolve hostnames only for the private-address safety check; failures fail closed.
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except (ValueError, IndexError):
            return True
        if (address.is_private or address.is_loopback or address.is_link_local
                or address.is_multicast or address.is_reserved or address.is_unspecified):
            return True
    return False


class _ValidatingRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Follow redirects only after re-applying the scheme/private-host guard."""

    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme not in ("http", "https") or not parsed.hostname \
                or _is_private_host(parsed.hostname):
            raise urllib.error.HTTPError(newurl, code,
                                         "redirect target blocked by link policy",
                                         headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _default_fetcher(url: str) -> tuple[str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "fish-harness/0.2"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         _ValidatingRedirectHandler())
    with opener.open(request, timeout=10) as response:
        content_type = response.headers.get("Content-Type", "")
        raw = response.read(200_000)
    encoding = "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type)
    if match:
        encoding = match.group(1)
    try:
        return raw.decode(encoding, errors="replace"), content_type
    except LookupError:
        return raw.decode("utf-8", errors="replace"), content_type


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    if limit <= 0 or len(text) <= limit:
        return text, False
    return text[:limit] + f"\n[truncated {len(text)} chars to {limit}]", True


def _expand_file(target: str, root: pathlib.Path, max_inline_chars: int) -> tuple[str, dict]:
    path = _resolve_inside(target, root)
    if path is None or not path.is_file():
        return (f"[context reference skipped: @file:{target} is outside the workspace or missing]",
                {"kind": "file", "target": target, "status": "skipped", "chars": 0,
         "reason": "outside_workspace_or_missing"})
    if _is_sensitive(path):
        return (f"[context reference skipped: @file:{target} is a protected credential path]",
                {"kind": "file", "target": target, "status": "skipped", "chars": 0,
                 "reason": "sensitive_path"})
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    max_read = max(1, int(max_inline_chars or 0) * 4 + 4096)
    try:
        with path.open("rb") as handle:
            raw = handle.read(max(0, min(size, max_read)))
    except OSError:
        return (f"[context reference skipped: @file:{target} unreadable]",
                {"kind": "file", "target": target, "status": "skipped", "chars": 0,
                 "reason": "unreadable"})
    if b"\x00" in raw[:8192]:
        return (f"[context reference skipped: @file:{target} is binary]",
                {"kind": "file", "target": target, "status": "skipped", "chars": 0,
                 "reason": "binary"})
    try:
        text = raw.decode("utf-8", errors="replace")
    except UnicodeDecodeError:
        return (f"[context reference skipped: @file:{target} is not UTF-8 text]",
                {"kind": "file", "target": target, "status": "skipped", "chars": 0,
                 "reason": "binary"})
    if size > len(raw):
        text = text[:max(0, int(max_inline_chars or 0) * 4)] if max_inline_chars else text
    text, truncated = _truncate(text, max_inline_chars)
    if size > len(raw):
        truncated = True
    numbered = "\n".join(f"{index:>4}| {line}" for index, line in enumerate(text.splitlines(), 1))
    block = f"[Context reference @file:{target}]\n{numbered}\n[End @file:{target}]"
    return block, {"kind": "file", "target": target,
                   "status": "truncated" if truncated else "ok",
                   "chars": len(text), "truncated": truncated}


def _expand_folder(target: str, root: pathlib.Path, max_inline_chars: int) -> tuple[str, dict]:
    path = _resolve_inside(target, root)
    if path is None or not path.is_dir():
        return (f"[context reference skipped: @folder:{target} is outside the workspace or missing]",
                {"kind": "folder", "target": target, "status": "skipped", "chars": 0,
                 "reason": "outside_workspace_or_missing"})
    entries = []
    try:
        for child in itertools.islice(path.rglob("*"), 4000):
            if len(entries) >= 200:
                break
            if any(part in _LIST_SKIP or part.startswith(".") for part in child.relative_to(path).parts):
                continue
            if not child.is_file():
                continue
            if _is_sensitive(child):
                continue
            rel = child.relative_to(root).as_posix()
            try:
                size = child.stat().st_size
            except OSError:
                size = 0
            entries.append(f"- {rel} ({size} B)")
    except OSError:
        pass
    text = "\n".join(entries) or "(empty folder)"
    text, truncated = _truncate(text, max_inline_chars)
    block = f"[Context reference @folder:{target}]\n{text}\n[End @folder:{target}]"
    return block, {"kind": "folder", "target": target,
                   "status": "truncated" if truncated else "ok",
                   "chars": len(text), "entries": len(entries), "truncated": truncated}


def _expand_image(target: str, root: pathlib.Path, max_inline_chars: int) -> tuple[str, dict]:
    path = _resolve_inside(target, root)
    if path is None or not path.is_file():
        return (f"[context reference skipped: @image:{target} is outside the workspace or missing]",
                {"kind": "image", "target": target, "status": "skipped", "chars": 0,
                 "reason": "outside_workspace_or_missing"})
    if _is_sensitive(path):
        return (f"[context reference skipped: @image:{target} is a protected path]",
                {"kind": "image", "target": target, "status": "skipped", "chars": 0,
                 "reason": "sensitive_path"})
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    block = (f"[Context reference @image:{target}] image file at {path} "
             f"({size} bytes); binary image is not inlined as text.")
    return block, {"kind": "image", "target": target, "status": "ok",
                   "chars": len(block), "bytes": size}


def _expand_link(target: str, max_inline_chars: int, fetcher=None) -> tuple[str, dict]:
    parsed = urllib.parse.urlparse(target)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return (f"[context reference skipped: @link:{target} unsupported URL]",
                {"kind": "link", "target": target, "status": "skipped", "chars": 0,
                 "reason": "unsupported_scheme"})
    if _is_private_host(parsed.hostname):
        return (f"[context reference skipped: @link:{target} private or loopback host blocked]",
                {"kind": "link", "target": target, "status": "skipped", "chars": 0,
                 "reason": "private_host"})
    try:
        if fetcher is None:
            value, content_type = _default_fetcher(target)
        else:
            value = fetcher(target)
            content_type = "text/plain" if isinstance(value, str) else "text/plain"
            if isinstance(value, tuple):
                value, content_type = value
        text = str(value or "")
    except Exception as exc:  # noqa: BLE001 - report fetch failure as skipped block
        return (f"[context reference skipped: @link:{target} fetch failed: {type(exc).__name__}]",
                {"kind": "link", "target": target, "status": "skipped", "chars": 0,
                 "reason": f"fetch_failed: {type(exc).__name__}"})
    text, truncated = _truncate(text, max_inline_chars)
    block = f"[Context reference @link:{target}]\n{text}\n[End @link:{target}]"
    return block, {"kind": "link", "target": target,
                   "status": "truncated" if truncated else "ok",
                   "chars": len(text), "truncated": truncated,
                   "content_type": content_type}


def expand_context_references(text: str, cwd: str | pathlib.Path, *,
                              max_inline_chars: int = 20000,
                              max_total_chars: int = 60000,
                              fetcher=None) -> ContextExpansion:
    """Expand reference lines (``@file:...`` etc.) into bounded context blocks."""
    root = pathlib.Path(cwd).resolve()
    lines = str(text or "").splitlines()
    if not any(_LINE_REF_RE.match(line.strip()) for line in lines):
        return ContextExpansion(expanded=str(text or ""))
    out: list[str] = []
    references: list[dict] = []
    skipped: list[dict] = []
    spent = 0
    for line in lines:
        stripped = line.strip()
        match = _LINE_REF_RE.match(stripped)
        if not match:
            out.append(line)
            continue
        kind, target = match.group(1), match.group(2).strip()
        out.append(line)
        remaining = max(0, int(max_total_chars or 0) - spent)
        if remaining <= 0:
            block = f"[context reference skipped: @{kind}:{target} total budget exhausted]"
            meta = {"kind": kind, "target": target, "status": "skipped", "chars": 0,
                    "reason": "total_budget_exhausted"}
        else:
            limit = min(int(max_inline_chars or 0), remaining)
            if kind == "file":
                block, meta = _expand_file(target, root, limit)
            elif kind == "folder":
                block, meta = _expand_folder(target, root, limit)
            elif kind == "image":
                block, meta = _expand_image(target, root, limit)
            else:
                block, meta = _expand_link(target, limit, fetcher=fetcher)
        out.append(block)
        references.append(meta)
        if meta.get("status") in ("skipped", "truncated"):
            skipped.append(meta)
        spent += len(block)
    return ContextExpansion(expanded="\n".join(out), references=references, skipped=skipped)
