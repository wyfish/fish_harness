"""IM gateway: pluggable adapters, pairing/authz, session routing and delivery ledger.

Mirrors Hermes' gateway architecture in a dependency-free form:
Message/SessionSource -> build_session_key -> authz/pairing -> SessionRouter ->
agent turn -> outbound send + delivery ledger.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .conversations import ConversationIndex

BUILTIN_ADAPTERS = ("memory", "filequeue", "webhook")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Message:
    platform: str
    chat_id: str
    user_id: str
    text: str
    chat_type: str = "dm"
    thread_id: str | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    reply_to: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class SessionSource:
    platform: str
    chat_id: str
    chat_type: str = "dm"
    user_id: str = ""
    thread_id: str | None = None
    scope_id: str | None = None
    profile: str = "default"
    agent: str | None = None
    workspace: str | None = None


@dataclass
class SendResult:
    ok: bool
    message_id: str = ""
    error: str = ""


def build_session_key(source: SessionSource) -> str:
    name = getattr(source, "profile", None) or "default"
    namespace = "agent:main" if name in (None, "default") else f"agent:{name}"
    parts = [namespace, source.platform, source.chat_type or "dm"]
    if getattr(source, "scope_id", None):
        parts.append(str(source.scope_id))
    parts.append(str(source.chat_id))
    if source.thread_id:
        parts.append(str(source.thread_id))
    if (source.chat_type or "dm") != "dm" and source.user_id:
        parts.append(str(source.user_id))
    return ":".join(parts)


class BaseAdapter:
    platform = "generic"
    max_message_length = 4000

    def __init__(self, platform: str | None = None):
        if platform:
            self.platform = platform
        self.on_message = None

    def connect(self) -> bool:
        return True

    def disconnect(self) -> None:
        return None

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        raise NotImplementedError

    def poll(self) -> list[Message]:
        return []


class MemoryAdapter(BaseAdapter):
    platform = "memory"

    def __init__(self, platform: str | None = None):
        super().__init__(platform)
        self.sent: list[dict] = []

    def inject(self, text: str, chat_id: str = "memory-chat", user_id: str = "memory-user",
               chat_type: str = "dm", thread_id: str | None = None) -> Message:
        return Message(platform=self.platform, chat_id=chat_id, user_id=user_id, text=text,
                       chat_type=chat_type, thread_id=thread_id)

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        self.sent.append({"chat_id": chat_id, "text": text, "reply_to": reply_to})
        return SendResult(ok=True, message_id=str(len(self.sent)))


class FileQueueAdapter(BaseAdapter):
    """Offline adapter: poll ``inbox.jsonl`` and append replies to ``outbox.jsonl``."""

    def __init__(self, home, platform: str = "filequeue"):
        super().__init__(platform)
        self.root = pathlib.Path(home) / "gateway" / platform
        self.root.mkdir(parents=True, exist_ok=True)
        self.inbox = self.root / "inbox.jsonl"
        self.outbox = self.root / "outbox.jsonl"
        self.offset_file = self.root / "offset.txt"

    def _offset(self) -> int:
        try:
            return int(self.offset_file.read_text().strip() or "0")
        except (OSError, ValueError):
            return 0

    def poll(self) -> list[Message]:
        if not self.inbox.is_file():
            return []
        lines = self.inbox.read_text(encoding="utf-8").splitlines()
        offset = self._offset()
        out: list[Message] = []
        for line in lines[offset:]:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            out.append(Message(platform=self.platform, chat_id=str(data.get("chat_id", "file-chat")),
                               user_id=str(data.get("user_id", "file-user")),
                               text=str(data.get("text", "")),
                               chat_type=str(data.get("chat_type", "dm")),
                               thread_id=data.get("thread_id")))
        self.offset_file.write_text(str(len(lines)), encoding="utf-8")
        return out

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        entry = {"chat_id": chat_id, "text": text, "reply_to": reply_to, "ts": _now()}
        with self.outbox.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return SendResult(ok=True, message_id=uuid.uuid4().hex[:8])


class WebhookAdapter(BaseAdapter):
    """HTTP webhook adapter: POST /webhook -> synchronous agent reply; GET /health.

    Requests must present the configured ``auth_key`` (``X-Webhook-Key`` header
    or ``Authorization: Bearer <key>``).  Without a configured key every POST
    is rejected (fail-closed).
    """

    platform = "webhook"

    def __init__(self, platform: str | None = None, auth_key: str = "", send_url: str = ""):
        super().__init__(platform)
        self.auth_key = str(auth_key or "")
        self.send_url = str(send_url or "")
        self.server = None
        self.thread = None
        self.port = 0

    def start(self, host: str = "127.0.0.1", port: int = 0) -> int:
        adapter = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002 - silence access logs
                return

            def _json(self, code: int, payload: dict) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):  # noqa: N802
                if self.path == "/health":
                    self._json(200, {"ok": True, "platform": adapter.platform})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self):  # noqa: N802
                if self.path != "/webhook":
                    self._json(404, {"error": "not found"})
                    return
                if not adapter.auth_key:
                    self._json(401, {"error": "webhook auth key is not configured"})
                    return
                supplied = self.headers.get("X-Webhook-Key") or ""
                if not supplied:
                    auth = self.headers.get("Authorization") or ""
                    if auth.lower().startswith("bearer "):
                        supplied = auth[7:].strip()
                if not supplied or not hmac.compare_digest(supplied, adapter.auth_key):
                    self._json(401, {"error": "unauthorized webhook request"})
                    return
                content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if content_type and content_type != "application/json":
                    self._json(415, {"error": "Content-Type must be application/json"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    payload = json.loads(self.rfile.read(min(length, 1_000_000)) or b"{}")
                except ValueError:
                    self._json(400, {"error": "invalid json"})
                    return
                if not isinstance(payload, dict):
                    self._json(400, {"error": "payload must be a JSON object"})
                    return
                message = Message(
                    platform=adapter.platform, chat_id=str(payload.get("chat_id", "web-chat")),
                    user_id=str(payload.get("user_id", "web-user")),
                    text=str(payload.get("text", "")),
                    chat_type=str(payload.get("chat_type", "dm")),
                    thread_id=payload.get("thread_id"))
                result = adapter.on_message(message) if adapter.on_message else None
                self._json(200, {
                    "reply": (result or {}).get("text"),
                    "session_id": (result or {}).get("session_id"),
                    "queued": bool((result or {}).get("queued")),
                })

        self.server = ThreadingHTTPServer((host, int(port)), Handler)
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       name=f"fish-webhook-{self.port}", daemon=True)
        self.thread.start()
        return self.port

    def stop(self) -> None:
        if self.server is not None:
            try:
                self.server.shutdown()
                self.server.server_close()
            finally:
                self.server = None
        if self.thread is not None:
            self.thread.join(timeout=2)
            self.thread = None

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        if not self.send_url:
            return SendResult(ok=True, message_id="webhook")
        payload = {"platform": self.platform, "chat_id": chat_id, "text": text,
                   "reply_to": reply_to, "thread_id": (metadata or {}).get("thread_id")}
        headers = {"Content-Type": "application/json"}
        if self.auth_key:
            headers["X-Webhook-Key"] = self.auth_key
        request = urllib.request.Request(
            self.send_url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                status = int(getattr(response, "status", 200) or 200)
                return SendResult(ok=200 <= status < 300, message_id="webhook",
                                  error="" if 200 <= status < 300 else f"HTTP {status}")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            return SendResult(ok=False, message_id="webhook",
                              error=f"{type(exc).__name__}: {exc}"[:300])


class TelegramAdapter(BaseAdapter):
    """Telegram Bot API adapter (stdlib): getUpdates polling + sendMessage."""

    platform = "telegram"
    max_message_length = 4096

    def __init__(self, platform: str | None = None, token: str = "",
                 base_url: str = "https://api.telegram.org", timeout: float = 15.0):
        super().__init__(platform or "telegram")
        self.token = str(token or "")
        self.base_url = str(base_url or "https://api.telegram.org").rstrip("/")
        self.timeout = timeout
        self.offset = 0

    def _url(self, method: str) -> str:
        return f"{self.base_url}/bot{self.token}/{method}"

    @staticmethod
    def _decode(response) -> dict:
        raw = response.read().decode("utf-8", errors="replace") or "{}"
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}

    def get_me(self) -> dict:
        request = urllib.request.Request(self._url("getMe"), method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = self._decode(response)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"telegram getMe failed: HTTP {exc.code}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise RuntimeError(f"telegram getMe failed: {exc}") from exc
        if not data.get("ok"):
            raise RuntimeError(str(data.get("description") or "telegram getMe rejected"))
        return data.get("result") or {}

    def poll(self) -> list[Message]:
        query = urllib.parse.urlencode({"offset": self.offset, "timeout": 0})
        request = urllib.request.Request(self._url("getUpdates") + "?" + query, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = self._decode(response)
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
            return []
        if not data.get("ok"):
            return []
        out: list[Message] = []
        for update in data.get("result") or []:
            if not isinstance(update, dict):
                continue
            try:
                self.offset = max(self.offset, int(update.get("update_id") or 0) + 1)
            except (TypeError, ValueError):
                pass
            msg = update.get("message") or update.get("edited_message") or {}
            if not isinstance(msg, dict):
                continue
            chat = msg.get("chat") or {}
            sender = msg.get("from") or {}
            text = msg.get("text") or msg.get("caption") or ""
            if not text or not chat.get("id"):
                continue
            chat_type = "dm" if str(chat.get("type") or "private") == "private" else "group"
            out.append(Message(
                platform=self.platform, chat_id=str(chat.get("id")),
                user_id=str(sender.get("id") or ""), text=str(text),
                chat_type=chat_type,
                reply_to=str(msg.get("message_id")) if msg.get("message_id") is not None else None,
                metadata={"message_id": msg.get("message_id")},
            ))
        return out

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        payload: dict = {"chat_id": str(chat_id), "text": str(text)}
        if reply_to:
            try:
                payload["reply_to_message_id"] = int(reply_to)
            except (TypeError, ValueError):
                pass
        request = urllib.request.Request(
            self._url("sendMessage"),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = self._decode(response)
        except urllib.error.HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8", errors="replace") or "{}")
                description = str(body.get("description") or f"HTTP {exc.code}")
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                description = f"HTTP {exc.code}"
            return SendResult(ok=False, error=f"telegram send failed: {description}")
        except (urllib.error.URLError, OSError, ValueError) as exc:
            return SendResult(ok=False, error=f"telegram send failed: {exc}")
        if not data.get("ok"):
            return SendResult(ok=False, error=str(data.get("description") or "telegram send rejected"))
        result = data.get("result") or {}
        return SendResult(ok=True, message_id=str(result.get("message_id") or ""))


class FeishuAdapter(BaseAdapter):
    """Feishu/Lark custom bot webhook adapter (text messages)."""

    platform = "feishu"

    def __init__(self, platform: str | None = None, webhook_url: str = "", timeout: float = 10.0):
        super().__init__(platform or "feishu")
        self.webhook_url = str(webhook_url or "")
        self.timeout = timeout

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        if not self.webhook_url:
            return SendResult(ok=False, error="feishu webhook_url is not configured")
        payload = {"msg_type": "text", "content": {"text": str(text)}}
        request = urllib.request.Request(
            self.webhook_url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            return SendResult(ok=False, error=f"feishu send failed: {exc}")
        if not isinstance(data, dict):
            return SendResult(ok=False, error="feishu send returned invalid response")
        code = data.get("code", data.get("StatusCode"))
        if code not in (0, None) or data.get("status") not in (None, "ok", "success"):
            return SendResult(ok=False, error=str(data.get("msg") or data.get("StatusMessage") or data))
        result = data.get("data") if isinstance(data.get("data"), dict) else {}
        return SendResult(ok=True, message_id=str(result.get("message_id") or ""))


class QQAdapter(BaseAdapter):
    """OneBot v11 HTTP adapter (send private/group messages)."""

    platform = "qq"

    def __init__(self, platform: str | None = None, base_url: str = "http://127.0.0.1:5700",
                 access_token: str = "", timeout: float = 10.0):
        super().__init__(platform or "qq")
        self.base_url = str(base_url or "http://127.0.0.1:5700").rstrip("/")
        self.access_token = str(access_token or "")
        self.timeout = timeout

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None) -> SendResult:
        group = bool((metadata or {}).get("group"))
        endpoint = "/send_group_msg" if group else "/send_private_msg"
        payload = {"message": str(text)}
        payload["group_id" if group else "user_id"] = str(chat_id)
        headers = {"Content-Type": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        request = urllib.request.Request(
            self.base_url + endpoint, data=json.dumps(payload).encode("utf-8"),
            headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            return SendResult(ok=False, error=f"qq send failed: {exc}")
        if not isinstance(data, dict):
            return SendResult(ok=False, error="qq send returned invalid response")
        if data.get("status") not in (None, "ok", "success") or data.get("retcode") not in (0, None):
            return SendResult(ok=False, error=str(data.get("message") or data.get("wording") or data))
        result = data.get("data") if isinstance(data.get("data"), dict) else {}
        return SendResult(ok=True, message_id=str(result.get("message_id") or ""))


class PairingStore:
    """Pairing codes stored as salted hashes with TTL and attempt limits."""

    def __init__(self, home, ttl: int = 600, max_attempts: int = 5):
        self.root = pathlib.Path(home) / "pairing"
        self.root.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl
        self.max_attempts = max_attempts

    def _load(self, path: pathlib.Path) -> dict:
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, path: pathlib.Path, data: dict) -> None:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    @staticmethod
    def _digest(salt: str, code: str) -> str:
        return hashlib.sha256(f"{salt}:{code}".encode("utf-8")).hexdigest()

    @staticmethod
    def _prune_expired(pending: dict, now: float) -> dict:
        return {key: entry for key, entry in pending.items()
                if float(entry.get("expires_at", 0)) > now}

    @staticmethod
    def _safe_platform(platform: str) -> str:
        value = str(platform or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value):
            raise ValueError(f"invalid platform: {platform!r}")
        return value

    def _pending_path(self, platform: str) -> pathlib.Path:
        return self.root / f"{self._safe_platform(platform)}-pending.json"

    def _approved_path(self, platform: str) -> pathlib.Path:
        return self.root / f"{self._safe_platform(platform)}-approved.json"

    def generate_code(self, platform: str, user_id: str, user_name: str = "") -> str:
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(8)
        pending = self._prune_expired(self._load(self._pending_path(platform)), time.time())
        digest = self._digest(salt, code)
        pending[digest] = {"salt": salt, "user_id": str(user_id), "user_name": str(user_name or ""),
                           "request_id": uuid.uuid4().hex[:10], "attempts": 0,
                           "created_at": _now(), "expires_at": time.time() + self.ttl}
        self._save(self._pending_path(platform), pending)
        return code

    def verify(self, platform: str, code: str, user_id: str | None = None) -> bool:
        pending_path = self._pending_path(platform)
        now = time.time()
        pending = self._prune_expired(self._load(pending_path), now)
        matched_key = None
        candidates = []
        for key, entry in pending.items():
            if user_id is not None and str(entry.get("user_id")) != str(user_id):
                continue
            candidates.append(key)
            if float(entry.get("expires_at", 0)) < now:
                continue
            if int(entry.get("attempts", 0)) >= self.max_attempts:
                continue
            if hmac.compare_digest(key, self._digest(str(entry.get("salt", "")), str(code))):
                matched_key = key
                break
        if matched_key is None:
            for key in candidates:
                pending[key]["attempts"] = int(pending[key].get("attempts", 0)) + 1
            self._save(pending_path, pending)
            return False
        entry = pending.pop(matched_key)
        self._save(pending_path, pending)
        approved_path = self._approved_path(platform)
        approved = self._load(approved_path)
        approved[str(entry.get("user_id"))] = {
            "approved_at": _now(), "user_name": entry.get("user_name") or "",
            "request_id": entry.get("request_id") or "",
        }
        self._save(approved_path, approved)
        return True

    def approve_user(self, platform: str, user_id: str) -> bool:
        """Approve a pending request directly by user id (desktop pairing action)."""
        pending_path = self._pending_path(platform)
        pending = self._load(pending_path)
        matched = [key for key, entry in pending.items()
                   if str(entry.get("user_id")) == str(user_id)]
        if not matched:
            return False
        entry = pending.pop(matched[0])
        for key in matched[1:]:
            pending.pop(key, None)
        self._save(pending_path, pending)
        approved_path = self._approved_path(platform)
        approved = self._load(approved_path)
        approved[str(user_id)] = {
            "approved_at": _now(), "user_name": entry.get("user_name") or "",
            "request_id": entry.get("request_id") or "",
        }
        self._save(approved_path, approved)
        return True

    def list_approved(self, platform: str) -> list[dict]:
        approved = self._load(self._approved_path(platform))
        return [{"user_id": str(user_id), "user_name": entry.get("user_name") or "",
                 "approved_at": entry.get("approved_at") or ""}
                for user_id, entry in approved.items() if isinstance(entry, dict)]

    def is_approved(self, platform: str, user_id: str) -> bool:
        approved = self._load(self._approved_path(platform))
        return str(user_id) in approved

    def revoke(self, platform: str, user_id: str) -> bool:
        path = self._approved_path(platform)
        approved = self._load(path)
        removed = approved.pop(str(user_id), None) is not None
        if removed:
            self._save(path, approved)
        return removed

    def list_pending(self, platform: str) -> list[dict]:
        pending = self._load(self._pending_path(platform))
        return [{"user_id": entry.get("user_id"), "user_name": entry.get("user_name") or "",
                 "request_id": entry.get("request_id") or "",
                 "attempts": entry.get("attempts", 0),
                 "expires_in": max(0, int(float(entry.get("expires_at", 0)) - time.time()))}
                for entry in pending.values()]


def parse_platform_event(platform: str, payload: dict):
    """Parse Feishu/QQ/generic webhook event payloads into (kind, value).

    Returns ("challenge", challenge_text) for Feishu URL verification, a
    :class:`Message` for message events, or None when the event is ignored.
    """
    platform = str(platform or "").lower()
    payload = payload if isinstance(payload, dict) else {}
    if platform == "feishu":
        if payload.get("type") == "url_verification" or "challenge" in payload:
            return ("challenge", str(payload.get("challenge") or ""))
        event = payload.get("event") if isinstance(payload.get("event"), dict) else {}
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        if not message:
            return None
        raw_content = message.get("content")
        content = raw_content
        if isinstance(raw_content, str):
            try:
                content = json.loads(raw_content)
            except ValueError:
                content = {"text": raw_content}
        if not isinstance(content, dict):
            content = {}
        text = str(content.get("text") or content.get("title") or "").strip()
        if not text:
            return None
        sender = event.get("sender") if isinstance(event.get("sender"), dict) else {}
        sender_id = sender.get("sender_id") if isinstance(sender.get("sender_id"), dict) else {}
        chat_type = "group" if str(message.get("chat_type") or "") == "group" else "dm"
        return Message(
            platform="feishu", chat_id=str(message.get("chat_id") or ""),
            user_id=str(sender_id.get("open_id") or sender_id.get("user_id") or ""),
            text=text, chat_type=chat_type,
            thread_id=str(message.get("root_id") or "") or None,
            reply_to=str(message.get("message_id") or "") or None,
            metadata={"message_id": message.get("message_id")})
    if platform == "qq":
        if str(payload.get("post_type") or "") != "message":
            return None
        text = str(payload.get("raw_message") or payload.get("message") or "").strip()
        if not text:
            return None
        sender = payload.get("sender") if isinstance(payload.get("sender"), dict) else {}
        group_id = payload.get("group_id")
        user_id = str(sender.get("user_id") or payload.get("user_id") or "")
        chat_id = str(group_id or payload.get("user_id") or user_id)
        chat_type = "group" if group_id else "dm"
        msg_id = payload.get("message_id")
        return Message(platform="qq", chat_id=chat_id, user_id=user_id, text=text,
                       chat_type=chat_type,
                       reply_to=str(msg_id) if msg_id is not None else None,
                       metadata={"message_id": msg_id})
    text = str(payload.get("text") or payload.get("content") or "").strip()
    if not text:
        return None
    return Message(platform=platform or "webhook",
                   chat_id=str(payload.get("chat_id") or "web-chat"),
                   user_id=str(payload.get("user_id") or "web-user"),
                   text=text, chat_type=str(payload.get("chat_type") or "dm"),
                   thread_id=payload.get("thread_id"))


class Gateway:
    def __init__(self, home, config: dict | None = None, runner=None, cwd="."):
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.gateway_dir = self.home / "gateway"
        self.gateway_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or {}
        self.cwd = cwd
        self.runner = runner
        self.adapters: dict[str, BaseAdapter] = {}
        self.pairing = PairingStore(self.home)
        self.index = ConversationIndex(self.home)
        self.routes_path = self.gateway_dir / "sessions.json"
        self.ledger_path = self.gateway_dir / "delivery.jsonl"
        self._routes = self._load_routes()
        self._active: set[str] = set()
        self._pending: dict[str, list] = {}
        self._lock = threading.Lock()

    # -- persistence ------------------------------------------------------
    def _load_routes(self) -> dict:
        if not self.routes_path.is_file():
            return {}
        try:
            data = json.loads(self.routes_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        routes = data.get("routes") if isinstance(data, dict) else None
        return routes if isinstance(routes, dict) else {}

    def _save_routes(self) -> None:
        payload = {"routes": self._routes, "updated_at": _now()}
        tmp = self.routes_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.routes_path)

    def routes(self) -> dict:
        return dict(self._routes)

    def register_adapter(self, adapter: BaseAdapter) -> BaseAdapter:
        adapter.on_message = self.handle_message
        self.adapters[adapter.platform] = adapter
        return adapter

    # -- authorization ----------------------------------------------------
    def _authorize(self, message: Message) -> str:
        gateway_cfg = self.config.get("gateway") or {}
        platform_cfg = (gateway_cfg.get("platforms") or {}).get(message.platform) or {}
        if (gateway_cfg.get("allow_all_users") or platform_cfg.get("allow_all_users")
                or str(os.environ.get("FISH_GATEWAY_ALLOW_ALL", "")).lower() in ("1", "true", "yes")):
            return "allow"
        users = [str(u) for u in (platform_cfg.get("allowed_users") or [])]
        chats = [str(c) for c in (platform_cfg.get("allowed_chats") or [])]
        if message.user_id in users or "*" in users or message.chat_id in chats:
            return "allow"
        if self.pairing.is_approved(message.platform, message.user_id):
            return "allow"
        if users or chats:
            return "ignore"
        return "pair"

    # -- delivery ---------------------------------------------------------
    def _deliver(self, adapter, message: Message, text: str, session_id: str | None) -> None:
        ok, error = True, None
        chunks = []
        remaining = str(text or "")
        limit = max(200, int(getattr(adapter, "max_message_length", 4000) or 4000))
        while remaining:
            chunks.append(remaining[:limit])
            remaining = remaining[limit:]
        if not chunks:
            chunks = [""]
        for chunk in chunks:
            if adapter is None:
                ok, error = False, "no adapter"
                break
            try:
                result = adapter.send(message.chat_id, chunk, reply_to=message.reply_to)
                if not result.ok:
                    ok, error = False, result.error or "send failed"
                    break
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                ok, error = False, f"{type(exc).__name__}: {exc}"
                break
        entry = {"id": uuid.uuid4().hex[:10], "platform": message.platform,
                 "chat_id": message.chat_id, "user_id": message.user_id,
                 "session_id": session_id, "text_sha256": hashlib.sha256(str(text or "").encode()).hexdigest(),
                 "status": "delivered" if ok else "failed", "error": error, "ts": _now()}
        with self.ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # -- default agent runner --------------------------------------------
    def _default_run(self, session_id: str | None, text: str, source: SessionSource):
        from .agent import FishRuntime
        from .types import UserInput

        runtime = FishRuntime(self.cwd, config=copy.deepcopy(self.config), home=self.home, provider=None)
        try:
            if session_id:
                session = runtime.sessions.open(session_id)
            else:
                session = runtime.sessions.create(
                    cwd=str(self.cwd), model=str(self.config.get("model", "mock-model")),
                    extra={"source": f"gateway:{source.platform}", "agent": source.agent})
            thread = runtime.create_thread(session=session)
            thread.start()
            try:
                thread.submit(UserInput(text=text))
                thread.wait_idle(timeout=60)
                reply = thread.log.last_assistant_text()
            finally:
                thread.stop(timeout=3)
            self.index.sync()
            return reply, thread.log.session_id
        finally:
            try:
                runtime.mcp.close_all()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass

    def _process(self, message: Message, adapter, source: SessionSource, key: str):
        decision = self._authorize(message)
        if decision == "ignore":
            return None
        if decision == "pair":
            code = self.pairing.generate_code(message.platform, message.user_id)
            text = f"Pairing required. Send this code to the operator: {code}"
            self._deliver(adapter, message, text, None)
            return {"text": text, "session_id": None, "pairing": True, "key": key}
        command = (message.text or "").strip()
        if command in ("/new", "/reset"):
            self._routes.pop(key, None)
            self._save_routes()
            text = "Started a new conversation."
            self._deliver(adapter, message, text, None)
            return {"text": text, "session_id": None, "key": key}
        if command == "/help":
            text = "Commands: /new (fresh conversation), /help"
            self._deliver(adapter, message, text, None)
            return {"text": text, "session_id": None, "key": key}
        route = self._routes.get(key) or {}
        session_id = route.get("session_id")
        if self.runner is not None:
            reply, new_session = self.runner(key, session_id, message.text, source)
        else:
            reply, new_session = self._default_run(session_id, message.text, source)
        if new_session and new_session != session_id:
            self._routes[key] = {"session_id": new_session, "platform": message.platform,
                                 "chat_id": message.chat_id, "user_id": message.user_id,
                                 "updated_at": _now()}
            self._save_routes()
        self._deliver(adapter, message, str(reply or ""), new_session)
        return {"text": reply, "session_id": new_session, "key": key}

    def ingest_webhook(self, platform: str, payload: dict, token: str | None = None):
        """Fail-closed inbound webhook handler for Feishu/QQ/generic events."""
        platform = str(platform or "").lower()
        gateway_cfg = self.config.get("gateway") or {}
        platform_cfg = (gateway_cfg.get("platforms") or {}).get(platform) or {}
        expected = str(platform_cfg.get("verification_token")
                       or platform_cfg.get("webhook_token") or "")
        if not expected:
            raise PermissionError(f"webhook verification token not configured for {platform}")
        supplied = str(token or "")
        if not supplied or not hmac.compare_digest(supplied, expected):
            raise PermissionError("invalid webhook verification token")
        parsed = parse_platform_event(platform, payload)
        if parsed is None:
            return {"ignored": True}
        kind, value = parsed
        if kind == "challenge":
            return {"challenge": value}
        message = value
        # Make sure a platform adapter exists for outbound delivery when configured.
        result = self.handle_message(message)
        return result or {"queued": True}

    # -- public API -------------------------------------------------------
    def handle_message(self, message: Message):
        adapter = self.adapters.get(message.platform)
        source = SessionSource(platform=message.platform, chat_id=message.chat_id,
                               chat_type=message.chat_type, user_id=message.user_id,
                               thread_id=message.thread_id)
        key = build_session_key(source)
        with self._lock:
            if key in self._active:
                self._pending.setdefault(key, []).append((message, adapter, source))
                return {"queued": True, "key": key}
            self._active.add(key)
        try:
            result = self._process(message, adapter, source, key)
            while True:
                with self._lock:
                    queue = self._pending.get(key)
                    if not queue:
                        self._active.discard(key)
                        break
                    nxt, nxt_adapter, nxt_source = queue.pop(0)
                self._process(nxt, nxt_adapter, nxt_source, key)
            return result
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            with self._lock:
                self._active.discard(key)
            raise

    def pair_approve(self, platform: str, code: str, user_id: str | None = None) -> bool:
        return self.pairing.verify(platform, code, user_id)

    def run_once(self) -> int:
        count = 0
        for adapter in list(self.adapters.values()):
            try:
                messages = adapter.poll()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                continue
            for message in messages:
                self.handle_message(message)
                count += 1
        return count

    def run(self, interval: float = 0.5, iterations: int | None = None) -> None:
        loops = 0
        while iterations is None or loops < iterations:
            self.run_once()
            loops += 1
            if iterations is None or loops < iterations:
                time.sleep(interval)

    def status(self) -> dict:
        return {
            "adapters": {name: type(adapter).__name__ for name, adapter in self.adapters.items()},
            "configured_adapters": sorted((self.config.get("gateway") or {}).get("adapters") or {}),
            "builtin_adapters": list(BUILTIN_ADAPTERS),
            "routes": len(self._routes),
            "pending": sum(len(q) for q in self._pending.values()),
            "ledger": str(self.ledger_path),
        }
