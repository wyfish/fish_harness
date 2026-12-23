"""Local multi-user tokens, role-based access control and audit logging.

Designed for the local/desktop HTTP API: users are stored hashed (SHA-256) in
``<home>/auth/users.json``; the legacy console token remains an admin identity.
Roles:
- admin: full access (users/config/plugins/profiles/remote writes)
- operator: read + normal writes (sessions/chat/cron/workspaces/etc.)
- viewer: read-only (GET/HEAD/OPTIONS)
Every mutating HTTP request is appended to ``<home>/audit/audit.jsonl``.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import pathlib
import secrets
import time
import urllib.parse

ROLES = ("admin", "operator", "viewer")
# Writes to these route heads can execute code, spawn processes, mint
# credentials or widen trust, so they are admin-only even though they are
# "normal" mutations from an operator's point of view.
_ADMIN_WRITE_PREFIXES = (
    "users", "config", "profiles", "plugins", "remote",
    "mcp", "cron", "trusted", "trusted-projects", "import",
    "connections", "connectors", "webhooks", "gateway",
)

def _normalize_path(path: str) -> str:
    """Decode percent-encoding (repeatedly) and canonicalise a request path.

    Authorization must look at the same path the router will dispatch on:
    ``%75sers`` and ``users`` are the same endpoint after ``unquote``.
    """
    raw = str(path or "").replace("\\", "/")
    for _ in range(3):
        decoded = urllib.parse.unquote(raw)
        if decoded == raw:
            break
        raw = decoded
    parts = [part for part in raw.strip("/").split("/") if part not in ("", ".", "..")]
    if len(parts) >= 2 and parts[0].lower() == "api" and parts[1].lower() == "v1":
        parts = parts[2:]
    return "/".join(parts)


def _hash_token(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _atomic_write(path: pathlib.Path, payload, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            if isinstance(payload, str):
                handle.write(payload)
            else:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
    finally:
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
    os.replace(tmp, path)


class UserStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.path = self.home / "auth" / "users.json"

    def _load(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if isinstance(data, dict):
            data = data.get("users")
        return [row for row in (data or []) if isinstance(row, dict) and row.get("name")]

    def _save(self, rows: list[dict]) -> None:
        _atomic_write(self.path, {"users": rows})

    @staticmethod
    def _public(row: dict) -> dict:
        return {"name": row.get("name"), "role": row.get("role"),
                "enabled": bool(row.get("enabled", True)),
                "created_at": row.get("created_at", 0.0),
                "last_used_at": row.get("last_used_at", 0.0)}

    def list_users(self) -> list[dict]:
        return [self._public(row) for row in self._load()]

    def has_users(self) -> bool:
        return bool(self._load())

    def get(self, name: str) -> dict | None:
        for row in self._load():
            if row.get("name") == str(name):
                return self._public(row)
        return None

    def create(self, name: str, role: str = "operator", token: str | None = None) -> tuple[dict, str]:
        name = str(name or "").strip()
        role = str(role or "operator").strip().lower()
        if not name or any(ch.isspace() for ch in name) or len(name) > 64:
            raise ValueError("invalid user name")
        if role not in ROLES:
            raise ValueError(f"invalid role: {role!r} (choose from {', '.join(ROLES)})")
        rows = self._load()
        for row in rows:
            if row.get("name") == name:
                raise FileExistsError(f"user already exists: {name}")
        raw_token = str(token or secrets.token_urlsafe(24))
        row = {"name": name, "role": role, "enabled": True,
               "token_hash": _hash_token(raw_token), "created_at": time.time(),
               "last_used_at": 0.0}
        rows.append(row)
        self._save(rows)
        return self._public(row), raw_token

    def set_role(self, name: str, role: str) -> dict | None:
        role = str(role or "").strip().lower()
        if role not in ROLES:
            raise ValueError(f"invalid role: {role!r}")
        rows = self._load()
        for row in rows:
            if row.get("name") == str(name):
                row["role"] = role
                self._save(rows)
                return self._public(row)
        return None

    def set_enabled(self, name: str, enabled: bool) -> dict | None:
        rows = self._load()
        for row in rows:
            if row.get("name") == str(name):
                row["enabled"] = bool(enabled)
                self._save(rows)
                return self._public(row)
        return None

    def remove(self, name: str) -> bool:
        rows = self._load()
        kept = [row for row in rows if row.get("name") != str(name)]
        if len(kept) == len(rows):
            return False
        self._save(kept)
        return True

    def verify_token(self, token: str) -> dict | None:
        supplied = str(token or "")
        if not supplied:
            return None
        digest = _hash_token(supplied)
        rows = self._load()
        for row in rows:
            if not row.get("enabled", True):
                continue
            stored = str(row.get("token_hash") or "")
            if stored and hmac.compare_digest(digest, stored):
                row["last_used_at"] = time.time()
                self._save(rows)
                return self._public(row)
        return None


def authorize(user: dict | None, method: str, path: str) -> tuple[bool, str]:
    """Return (allowed, reason) for a request path/method given an identity."""
    if not isinstance(user, dict) or not user.get("name"):
        return False, "unauthorized"
    role = str(user.get("role") or "viewer").lower()
    method = str(method or "GET").upper()
    clean = _normalize_path(path)
    head = clean.split("/", 1)[0].lower()
    if role != "admin" and head in ("users", "audit"):
        return False, f"forbidden: {head} requires admin role"
    if role == "admin":
        return True, ""
    if role == "viewer":
        if method in ("GET", "HEAD", "OPTIONS"):
            return True, ""
        return False, "forbidden: viewer role is read-only"
    if role == "operator":
        if method in ("GET", "HEAD", "OPTIONS"):
            return True, ""
        if head in _ADMIN_WRITE_PREFIXES:
            return False, f"forbidden: operator cannot modify {head}"
        return True, ""
    return False, "forbidden: unknown role"


class AuditLog:
    def __init__(self, home):
        self.path = pathlib.Path(home) / "audit" / "audit.jsonl"

    def record(self, *, user: str, role: str, method: str, path: str,
               status: int = 200, action: str = "", detail: str = "") -> dict:
        row = {"ts": time.time(), "user": user, "role": role, "method": method,
               "path": path, "status": int(status), "action": action or f"{method} {path}",
               "detail": str(detail or "")[:500]}
        try:
            from .platform_utils import rotate_jsonl
            rotate_jsonl(self.path, 5_000_000, backup_count=2)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError:
            pass
        return row

    def entries(self, limit: int = 100) -> list[dict]:
        if not self.path.is_file():
            return []
        rows = []
        try:
            for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
        except OSError:
            return []
        return rows[-max(1, int(limit or 100)):]


def make_session_cookie(secret: str, username: str) -> str:
    mac = hmac.new(str(secret).encode("utf-8"), f"session:{username}".encode("utf-8"),
                   hashlib.sha256).hexdigest()
    return f"{username}:{mac}"


def verify_session_cookie(secret: str, value: str) -> str:
    raw = str(value or "")
    if ":" not in raw:
        return ""
    username, _, mac = raw.rpartition(":")
    if not username or not mac:
        return ""
    expected = hmac.new(str(secret).encode("utf-8"), f"session:{username}".encode("utf-8"),
                        hashlib.sha256).hexdigest()
    if hmac.compare_digest(mac, expected):
        return username
    return ""
