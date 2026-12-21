"""Weixin (personal WeChat) connection over Tencent's iLink Bot API.

Dependency-free implementation of the endpoints Hermes' official weixin plugin
uses: QR login (get_bot_qrcode / get_qrcode_status), long-poll inbound
(getupdates) and text replies (sendmessage). Media CDN transfer is out of scope
for Fish; text is carried end to end and context tokens are persisted per peer.
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ILINK_BASE_URL = "https://ilinkai.weixin.qq.com"
ILINK_APP_ID = "bot"
CHANNEL_VERSION = "2.2.0"
ILINK_APP_CLIENT_VERSION = (2 << 16) | (2 << 8) | 0
EP_GET_UPDATES = "ilink/bot/getupdates"
EP_SEND_MESSAGE = "ilink/bot/sendmessage"
EP_GET_BOT_QR = "ilink/bot/get_bot_qrcode"
EP_GET_QR_STATUS = "ilink/bot/get_qrcode_status"
ITEM_TEXT = 1
MSG_TYPE_BOT = 2
MSG_STATE_FINISH = 2
SESSION_EXPIRED_ERRCODE = -14


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _atomic_write(path: pathlib.Path, data: dict, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if mode is not None:
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
    os.replace(tmp, path)
    if mode is not None:
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def account_dir(home) -> pathlib.Path:
    root = pathlib.Path(home) / "weixin" / "accounts"
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_account(home, *, account_id: str, token: str, base_url: str = ILINK_BASE_URL,
                 user_id: str = "") -> pathlib.Path:
    safe = "".join(ch if (ch.isalnum() or ch in "._@-") else "_" for ch in str(account_id)) or "account"
    path = account_dir(home) / f"{safe}.json"
    _atomic_write(path, {"account_id": account_id, "token": token, "base_url": base_url,
                         "user_id": user_id, "saved_at": _now()}, 0o600)
    return path


def _headers(token: str | None, body: str = "") -> dict[str, str]:
    uin = base64.b64encode(str(int.from_bytes(secrets.token_bytes(4), "big")).encode()).decode()
    headers = {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "X-WECHAT-UIN": uin,
        "iLink-App-Id": ILINK_APP_ID,
        "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION),
    }
    if body:
        headers["Content-Length"] = str(len(body.encode("utf-8")))
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _request(method: str, url: str, headers: dict, body: str | None, timeout: float) -> dict:
    data = body.encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    host = urllib.parse.urlparse(url).hostname or ""
    if host in ("127.0.0.1", "localhost", "::1"):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    else:
        opener = urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"iLink {method} {url} HTTP {exc.code}: {raw}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"iLink {method} {url} failed: {exc.reason}") from exc
    try:
        data_obj = json.loads(raw)
    except ValueError as exc:
        raise RuntimeError(f"iLink {method} {url} returned non-JSON: {raw[:200]}") from exc
    if not isinstance(data_obj, dict):
        raise RuntimeError(f"iLink {method} {url} returned unexpected payload")
    return data_obj


def _validate_ilink_base(base_url: str) -> str:
    from .permissions import validate_outbound_url
    try:
        return validate_outbound_url(base_url, allow_loopback_http=True)
    except ValueError as exc:
        raise RuntimeError(f"invalid iLink base_url: {exc}") from exc


def api_get(base_url: str, endpoint: str, timeout: float = 35.0) -> dict:
    clean = (base_url or ILINK_BASE_URL).rstrip("/")
    clean = _validate_ilink_base(clean)
    headers = {"iLink-App-Id": ILINK_APP_ID,
               "iLink-App-ClientVersion": str(ILINK_APP_CLIENT_VERSION)}
    return _request("GET", f"{clean}/{endpoint}", headers, None, timeout)


def api_post(base_url: str, endpoint: str, payload: dict, token: str | None = None,
             timeout: float = 15.0) -> dict:
    clean = (base_url or ILINK_BASE_URL).rstrip("/")
    clean = _validate_ilink_base(clean)
    body = json.dumps({**payload, "base_info": {"channel_version": CHANNEL_VERSION}},
                      ensure_ascii=False, separators=(",", ":"))
    headers = _headers(token, body)
    return _request("POST", f"{clean}/{endpoint}", headers, body, timeout)


def qr_start(bot_type: str = "3", base_url: str | None = None) -> dict:
    base = (base_url or ILINK_BASE_URL).rstrip("/")
    response = api_get(base, f"{EP_GET_BOT_QR}?bot_type={urllib.parse.quote(str(bot_type))}")
    qrcode = str(response.get("qrcode") or "")
    qrcode_url = str(response.get("qrcode_img_content") or "")
    if not qrcode:
        raise RuntimeError("iLink QR response missing qrcode")
    return {"qrcode": qrcode, "url": qrcode_url or qrcode, "base_url": base}


def qr_status(qrcode: str, base_url: str | None = None) -> dict:
    if not str(qrcode or "").strip():
        raise ValueError("qrcode is required")
    base = (base_url or ILINK_BASE_URL).rstrip("/")
    response = api_get(base, f"{EP_GET_QR_STATUS}?qrcode={urllib.parse.quote(qrcode)}")
    status = str(response.get("status") or "wait")
    if status == "wait":
        return {"state": "waiting", "base_url": base}
    if status == "scaned":
        return {"state": "scanned", "base_url": base}
    if status == "scaned_but_redirect" and response.get("redirect_host"):
        redirect_host = str(response["redirect_host"]).strip().lower()
        if not (redirect_host == "weixin.qq.com" or redirect_host.endswith(".weixin.qq.com")):
            return {"state": "error", "error": "iLink returned an untrusted redirect host"}
        new_base = f"https://{redirect_host}"
        return {"state": "scanned", "base_url": new_base, "redirect": True}
    if status == "expired":
        return {"state": "expired", "base_url": base}
    if status == "confirmed":
        account_id = str(response.get("ilink_bot_id") or "")
        token = str(response.get("bot_token") or "")
        if not account_id or not token:
            return {"state": "error", "error": "iLink QR confirmed but credential payload was incomplete"}
        confirmed_base = str(response.get("baseurl") or base)
        try:
            confirmed_base = _validate_ilink_base(confirmed_base.rstrip("/"))
        except RuntimeError as exc:
            return {"state": "error", "error": str(exc)}
        return {"state": "confirmed", "account_id": account_id, "token": token,
                "base_url": confirmed_base,
                "user_id": str(response.get("ilink_user_id") or "")}
    return {"state": "waiting", "base_url": base, "raw_status": status}


def extract_text(item_list: list) -> str:
    for item in item_list or []:
        if isinstance(item, dict) and item.get("type") == ITEM_TEXT:
            text_item = item.get("text_item") or {}
            text = str(text_item.get("text") or "")
            ref = item.get("ref_msg") or {}
            ref_item = ref.get("message_item") if isinstance(ref, dict) else None
            if isinstance(ref_item, dict) and ref_item.get("type") == ITEM_TEXT:
                ref_text = str((ref_item.get("text_item") or {}).get("text") or "")
                title = str(ref.get("title") or "")
                prefix = " | ".join(part for part in (title, ref_text) if part)
                if prefix:
                    return f"[引用: {prefix}]\n{text}".strip()
            return text
    for item in item_list or []:
        if isinstance(item, dict) and item.get("type") == 3:
            voice_item = item.get("voice_item") or {}
            voice_text = str(voice_item.get("text") or "")
            if voice_text:
                return f"[语音转写]\n{voice_text}"
    return ""


class ContextTokenStore:
    """Per-account context tokens keyed by peer user id, persisted 0600."""

    def __init__(self, home, account_id: str):
        self.home = pathlib.Path(home)
        self.account_id = str(account_id)
        safe = "".join(ch if (ch.isalnum() or ch in "._@-") else "_" for ch in self.account_id) or "account"
        self.path = account_dir(self.home) / f"{safe}.context-tokens.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def get(self, peer: str) -> str:
        return str(self._load().get(str(peer)) or "")

    def set(self, peer: str, token: str) -> None:
        data = self._load()
        data[str(peer)] = str(token)
        _atomic_write(self.path, data, 0o600)


class WeixinAdapter:
    """Gateway adapter for text DMs over the Weixin iLink Bot API."""

    platform = "weixin"
    max_message_length = 4000

    def __init__(self, home, account_id: str, token: str, base_url: str | None = None):
        self.home = pathlib.Path(home)
        self.account_id = str(account_id)
        self.token = str(token)
        self.base_url = (base_url or ILINK_BASE_URL).rstrip("/")
        self.context_tokens = ContextTokenStore(self.home, self.account_id)
        self.on_message = None
        self.last_error = ""
        self.sync_path = account_dir(self.home) / (
            "".join(ch if (ch.isalnum() or ch in "._@-") else "_" for ch in self.account_id) + ".sync.json")

    def _sync_buf(self) -> str:
        try:
            data = json.loads(self.sync_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        return str(data.get("get_updates_buf") or "") if isinstance(data, dict) else ""

    def _save_sync_buf(self, buf: str) -> None:
        _atomic_write(self.sync_path, {"get_updates_buf": buf})

    def poll(self, timeout: float = 35.0) -> list:
        from .im import Message

        sync_buf = self._sync_buf()
        try:
            response = api_post(self.base_url, EP_GET_UPDATES, {"get_updates_buf": sync_buf},
                                token=self.token, timeout=timeout)
        except RuntimeError as exc:
            self.last_error = str(exc)
            return []
        ret, errcode = response.get("ret", 0), response.get("errcode", 0)
        if ret not in (0, None) or errcode not in (0, None):
            self.last_error = f"getupdates ret={ret} errcode={errcode} errmsg={response.get('errmsg', '')}"
            return []
        out = []
        for raw in response.get("msgs") or []:
            if not isinstance(raw, dict):
                continue
            sender = str(raw.get("from_user_id") or "").strip()
            if not sender or sender == self.account_id:
                continue
            context_token = str(raw.get("context_token") or "")
            if context_token:
                self.context_tokens.set(sender, context_token)
            text = extract_text(raw.get("item_list") or [])
            if not text:
                continue
            out.append(Message(platform=self.platform, chat_id=sender, user_id=sender,
                               text=text, metadata={"context_token": context_token,
                                                    "message_id": str(raw.get("message_id") or "")}))
        if response.get("get_updates_buf") and str(response["get_updates_buf"]) != sync_buf:
            self._save_sync_buf(str(response["get_updates_buf"]))
        return out

    def send(self, chat_id: str, text: str, reply_to: str | None = None,
             metadata: dict | None = None):
        from .im import SendResult

        if not str(text or "").strip():
            return SendResult(ok=False, error="text must not be empty")
        context_token = None
        if isinstance(metadata, dict):
            context_token = metadata.get("context_token")
        if not context_token:
            context_token = self.context_tokens.get(chat_id) or None
        msg = {
            "from_user_id": "",
            "to_user_id": str(chat_id),
            "client_id": uuid.uuid4().hex,
            "message_type": MSG_TYPE_BOT,
            "message_state": MSG_STATE_FINISH,
            "item_list": [{"type": ITEM_TEXT, "text_item": {"text": str(text)}}],
        }
        if context_token:
            msg["context_token"] = context_token
        try:
            response = api_post(self.base_url, EP_SEND_MESSAGE, {"msg": msg}, token=self.token)
        except RuntimeError as exc:
            self.last_error = str(exc)
            return SendResult(ok=False, error=str(exc))
        ret, errcode = response.get("ret", 0), response.get("errcode", 0)
        if ret not in (0, None) or errcode not in (0, None):
            error = f"sendmessage ret={ret} errcode={errcode} errmsg={response.get('errmsg', '')}"
            self.last_error = error
            return SendResult(ok=False, error=error)
        self.last_error = ""
        return SendResult(ok=True, message_id=str(response.get("message_id") or response.get("msg_id") or uuid.uuid4().hex[:8]))
