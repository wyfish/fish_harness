"""Connections: app connectors (Hermes-style directory/accounts) and messaging platforms.

App connectors are local accounts with token credentials kept in a 0600 file; the
API never returns credential values. Messaging platforms store their env-style
configuration locally (0600) with enable/disable, status, and pairing approval
bridged to :class:`fish_harness.im.PairingStore`.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import uuid
from datetime import datetime, timezone

_CATALOG_PATH = pathlib.Path(__file__).with_name("data") / "connector_catalog.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write(path: pathlib.Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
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


def load_app_catalog() -> dict:
    try:
        data = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"categories": [], "apps": []}
    if not isinstance(data, dict):
        return {"categories": [], "apps": []}
    return data


def catalog_payload() -> dict:
    return copy.deepcopy(load_app_catalog())


def find_app(slug: str) -> dict | None:
    wanted = str(slug or "").strip().lower()
    if not wanted:
        return None
    for app in load_app_catalog().get("apps", []):
        if app.get("slug") == wanted:
            return app
        if wanted in (app.get("aliases") or []):
            return app
    return None


class ConnectionStore:
    """App connectors: catalog + local accounts + 0600 credential storage."""

    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.root = self.home / "connections"
        self.root.mkdir(parents=True, exist_ok=True)
        self.apps_file = self.root / "apps.json"
        self.creds_file = self.root / "app_credentials.json"

    @staticmethod
    def _read_list(path: pathlib.Path) -> list[dict]:
        if not path.is_file():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict) and item.get("id") and item.get("slug")]

    @staticmethod
    def _read_dict(path: pathlib.Path) -> dict:
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _accounts(self) -> list[dict]:
        return self._read_list(self.apps_file)

    def _save_accounts(self, rows: list[dict]) -> None:
        _atomic_write(self.apps_file, json.dumps(rows, ensure_ascii=False, indent=2) + "\n")

    def _credentials(self) -> dict:
        return self._read_dict(self.creds_file)

    def _save_credentials(self, data: dict) -> None:
        _atomic_write(self.creds_file, json.dumps(data, ensure_ascii=False, indent=2) + "\n", 0o600)

    @staticmethod
    def _public_account(row: dict, creds: dict) -> dict:
        stored = creds.get(row["id"]) or {}
        return {
            "id": row["id"],
            "slug": row["slug"],
            "name": row.get("name") or row["slug"],
            "alias": row.get("alias") or row.get("name") or row["slug"],
            "connected_at": row.get("connected_at") or "",
            "configured": True,
            "credential_fields": sorted(stored.keys()),
        }

    def accounts(self, slug: str | None = None) -> list[dict]:
        creds = self._credentials()
        rows = self._accounts()
        out = []
        for row in rows:
            app = find_app(row.get("slug", ""))
            canonical = app["slug"] if app else row.get("slug")
            if slug and canonical != slug and row.get("slug") != slug:
                continue
            item = self._public_account(row, creds)
            if app:
                item["slug"] = canonical
                item["name"] = app.get("name", item["name"])
            out.append(item)
        out.sort(key=lambda item: item.get("connected_at") or "")
        return out

    def _unique_alias(self, rows: list[dict], slug: str, base: str) -> str:
        existing = {str(row.get("alias") or "") for row in rows if row.get("slug") == slug}
        if base not in existing:
            return base
        n = 2
        while f"{base} {n}" in existing:
            n += 1
        return f"{base} {n}"

    def connect_app(self, slug: str, alias: str | None = None, credentials: dict | None = None) -> dict:
        app = find_app(slug)
        if app is None:
            raise KeyError(f"unknown app: {slug}")
        credentials = dict(credentials or {})
        stored: dict[str, str] = {}
        if app.get("auth") == "token":
            token = str(credentials.get("token") or credentials.get("access_token") or "").strip()
            if not token:
                label = app.get("credential_label") or "访问令牌"
                raise ValueError(f"{label} is required")
            stored["token"] = token
        rows = self._accounts()
        canonical = app["slug"]
        base = (alias or "").strip() or app.get("name") or canonical
        account_id = uuid.uuid4().hex[:12]
        record = {
            "id": account_id,
            "slug": canonical,
            "name": app.get("name") or canonical,
            "alias": self._unique_alias(rows, canonical, base),
            "connected_at": _now(),
        }
        rows.append(record)
        self._save_accounts(rows)
        creds = self._credentials()
        creds[account_id] = stored
        self._save_credentials(creds)
        return self._public_account(record, creds)

    def disconnect_app(self, account_id: str, slug: str | None = None) -> dict:
        rows = self._accounts()
        found = None
        keep = []
        for row in rows:
            if row["id"] == account_id:
                if slug and row.get("slug") != slug:
                    keep.append(row)
                    continue
                found = row
                continue
            keep.append(row)
        if found is None:
            raise KeyError(f"unknown app account: {account_id}")
        creds = self._credentials()
        public = self._public_account(found, creds)
        self._save_accounts(keep)
        creds.pop(account_id, None)
        self._save_credentials(creds)
        return public

    def rename_account(self, account_id: str, alias: str) -> dict:
        clean = str(alias or "").strip()
        if not clean:
            raise ValueError("account alias must not be empty")
        rows = self._accounts()
        found = None
        for row in rows:
            if row["id"] == account_id:
                row["alias"] = clean
                found = row
                break
        if found is None:
            raise KeyError(f"unknown app account: {account_id}")
        self._save_accounts(rows)
        return self._public_account(found, self._credentials())

    def apps_payload(self) -> dict:
        data = catalog_payload()
        accounts = self.accounts()
        return {
            "categories": data.get("categories") or [],
            "apps": data.get("apps") or [],
            "accounts": accounts,
        }


# ---------------------------------------------------------------------------
# Messaging platforms (Hermes Connections › Messaging parity, local config)


def _field(key: str, label: str, prompt: str, help_text: str = "", *, required: bool = False,
           advanced: bool = False, secret: bool = False, placeholder: str = "") -> dict:
    return {"key": key, "label": label, "prompt": prompt, "help": help_text,
            "required": required, "advanced": advanced, "secret": secret,
            "placeholder": placeholder or prompt}


MESSAGING_PLATFORMS: list[dict] = [
    {
        "id": "weixin", "name": "微信（Weixin）", "description": "通过微信扫码连接个人微信（腾讯 iLink Bot API）。",
        "intro": "点击「获取二维码」并用微信扫码确认。Fish 通过腾讯 iLink Bot API 连接，登录后自动保存凭据并启用微信；私聊最稳定，普通微信群通常无法邀请 iLink 机器人。",
        "docs_url": "https://github.com/NousResearch/hermes-official-plugins/tree/main/weixin",
        "fields": [
            _field("WEIXIN_ACCOUNT_ID", "微信账号 ID", "扫码登录后自动填入",
                   "通过微信扫码登录 iLink Bot API 获取；也可手动填写已有账号 ID。", required=True),
            _field("WEIXIN_TOKEN", "微信令牌", "粘贴 WEIXIN_TOKEN",
                   "通过微信扫码登录获取的 iLink 认证令牌。", required=True, secret=True),
            _field("WEIXIN_BASE_URL", "iLink API 地址", "https://ilinkai.weixin.qq.com",
                   "一般保持默认；企业代理或测试环境可覆盖。"),
            _field("WEIXIN_DM_POLICY", "私信策略", "pairing",
                   "open（开放）、allowlist（仅白名单）、pairing（配对批准，默认）、disabled（禁用）。"),
            _field("WEIXIN_ALLOWED_USERS", "允许的微信用户 ID", "逗号分隔的用户 ID",
                   "留空时按私信策略（默认配对）处理。"),
            _field("WEIXIN_HOME_CHANNEL", "默认会话 ID", "微信聊天 ID",
                   "cron 与通知默认投递的微信会话。", advanced=True),
            _field("WEIXIN_ALLOW_ALL_USERS", "允许所有微信用户", "true / false",
                   "设为 true 可跳过白名单与配对。", advanced=True),
            _field("WEIXIN_GROUP_POLICY", "群消息策略", "open / allowlist / disabled",
                   "默认 disabled；iLink 机器人通常无法加入普通微信群。", advanced=True),
        ],
    },
    {
        "id": "wecom", "name": "企业微信（WeCom）", "description": "通过企业微信 AI Bot 或自建应用回调与 Fish 对话。",
        "intro": "在企业微信管理控制台创建 AI Bot，复制 Bot ID 与密钥；或按自建应用回调模式填写 Corp ID、Secret 与 Agent ID。",
        "docs_url": "https://github.com/NousResearch/hermes-labs-plugins/tree/main/wecom",
        "fields": [
            _field("WECOM_BOT_ID", "AI Bot ID", "企业微信 AI Bot ID",
                   "来自企业微信管理控制台的 AI Bot ID。", required=True),
            _field("WECOM_SECRET", "AI Bot 密钥", "企业微信 AI Bot 密钥",
                   "来自企业微信管理控制台的 AI Bot 密钥。", required=True, secret=True),
            _field("WECOM_ALLOWED_USERS", "允许的企业微信用户 ID", "逗号分隔的用户 ID",
                   "留空时按配对策略处理。"),
            _field("WECOM_WEBSOCKET_URL", "WebSocket 地址", "wss://openws.work.weixin.qq.com",
                   "一般保持默认；私有部署可覆盖。", advanced=True),
            _field("WECOM_HOME_CHANNEL", "默认会话 ID", "企业微信聊天 ID",
                   "cron 与通知默认投递的会话。", advanced=True),
            _field("WECOM_CALLBACK_CORP_ID", "回调 Corp ID", "企业 Corp ID",
                   "自建应用回调模式使用。", advanced=True),
            _field("WECOM_CALLBACK_CORP_SECRET", "回调 Corp Secret", "自建应用企业密钥",
                   "自建应用回调模式使用。", advanced=True, secret=True),
            _field("WECOM_CALLBACK_AGENT_ID", "回调 Agent ID", "自建应用 Agent ID",
                   "自建应用回调模式使用。", advanced=True),
        ],
    },
    {
        "id": "telegram", "name": "Telegram", "description": "通过 Telegram 机器人与 Fish 对话。",
        "intro": "在 Telegram 中找到 @BotFather，发送 /newbot，然后复制它返回的机器人令牌。",
        "docs_url": "https://core.telegram.org/bots#botfather",
        "fields": [
            _field("TELEGRAM_BOT_TOKEN", "机器人令牌", "123456:ABC-DEF...",
                   "向 @BotFather 发送 /newbot 获取机器人令牌。", required=True, secret=True),
            _field("TELEGRAM_ALLOWED_USERS", "允许的用户 ID", "例如：123456789,987654321",
                   "逗号分隔。留空时，首次发消息的用户需要通过配对批准。"),
            _field("TELEGRAM_HOME_CHANNEL", "默认会话 ID", "例如：123456789", advanced=True),
            _field("TELEGRAM_PROXY", "代理地址", "http://127.0.0.1:7890", advanced=True),
        ],
    },
    {
        "id": "discord", "name": "Discord", "description": "通过 Discord 机器人与服务器频道或私信对话。",
        "intro": "在 Discord Developer Portal 创建应用并添加 Bot，复制它的令牌，然后邀请 Bot 到你的服务器。",
        "docs_url": "https://discord.com/developers/applications",
        "fields": [
            _field("DISCORD_BOT_TOKEN", "机器人令牌", "粘贴 Discord Bot Token",
                   "在 Discord Developer Portal 的 Bot 页面复制令牌。", required=True, secret=True),
            _field("DISCORD_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的用户 ID",
                   "留空时通过配对批准用户。"),
            _field("DISCORD_HOME_CHANNEL", "默认频道", "频道 ID", advanced=True),
            _field("DISCORD_REPLY_TO_MODE", "回复模式", "first / all / new", advanced=True),
            _field("DISCORD_ALLOW_ALL_USERS", "允许所有用户", "true / false",
                   "开启后将跳过配对批准。", advanced=True),
        ],
    },
    {
        "id": "slack", "name": "Slack", "description": "在 Slack 频道与私信中与 Fish 协作。",
        "intro": "创建一个 Slack 应用，启用 Socket Mode，安装到工作区，然后复制 Bot Token 与 App-Level Token。",
        "docs_url": "https://api.slack.com/apps",
        "fields": [
            _field("SLACK_BOT_TOKEN", "Bot Token", "xoxb-...", "以 xoxb- 开头的机器人令牌。",
                   required=True, secret=True),
            _field("SLACK_APP_TOKEN", "App-Level Token", "xapp-...",
                   "以 xapp- 开头、带 connections:write 权限的令牌。", required=True, secret=True),
            _field("SLACK_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的 Slack 用户 ID",
                   "留空时通过配对批准用户。"),
            _field("SLACK_HOME_CHANNEL", "默认频道", "频道 ID", advanced=True),
        ],
    },
    {
        "id": "matrix", "name": "Matrix", "description": "在 Matrix 房间与私信中与 Fish 对话。",
        "intro": "使用机器人账号登录你的 Matrix 主服务器，然后复制访问令牌、用户 ID 与主服务器 URL。",
        "docs_url": "https://matrix.org/ecosystem/servers/",
        "fields": [
            _field("MATRIX_HOMESERVER", "主服务器 URL", "https://matrix.example.org",
                   "你的 Matrix homeserver 地址。", required=True),
            _field("MATRIX_USER_ID", "用户 ID", "@fish:example.org", "机器人账号的 Matrix 用户 ID。",
                   required=True),
            _field("MATRIX_ACCESS_TOKEN", "访问令牌", "粘贴 Matrix access token",
                   "机器人账号的访问令牌。", required=True, secret=True),
            _field("MATRIX_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的用户 ID",
                   "留空时通过配对批准用户。"),
        ],
    },
    {
        "id": "signal", "name": "Signal", "description": "通过 signal-cli REST 桥接与 Fish 对话。",
        "intro": "在可访问的位置运行 signal-cli REST bridge，然后填写 URL 与已注册的电话号码。",
        "docs_url": "https://github.com/bbernhard/signal-cli-rest-api",
        "fields": [
            _field("SIGNAL_HTTP_URL", "REST 桥接 URL", "http://127.0.0.1:8080",
                   "signal-cli-rest-api 的基础地址。", required=True),
            _field("SIGNAL_ACCOUNT", "账号电话号码", "+15551234567", "已注册到 signal-cli 的号码。",
                   required=True),
            _field("SIGNAL_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的电话号码或 UUID",
                   "留空时通过配对批准用户。"),
        ],
    },
    {
        "id": "mattermost", "name": "Mattermost", "description": "连接到 Mattermost 频道与私信。",
        "intro": "在 Mattermost 服务器创建机器人账号或个人访问令牌，然后填写服务器 URL 与令牌。",
        "docs_url": "https://mattermost.com/deploy/",
        "fields": [
            _field("MATTERMOST_URL", "服务器 URL", "https://chat.example.com",
                   "Mattermost 服务器地址。", required=True),
            _field("MATTERMOST_TOKEN", "访问令牌", "粘贴 Mattermost token", "机器人访问令牌。",
                   required=True, secret=True),
            _field("MATTERMOST_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的用户 ID",
                   "留空时通过配对批准用户。"),
            _field("MATTERMOST_HOME_CHANNEL", "默认频道", "频道 ID", advanced=True),
            _field("MATTERMOST_ALLOW_ALL_USERS", "允许所有用户", "true / false",
                   "开启后将跳过配对批准。", advanced=True),
        ],
    },
    {
        "id": "whatsapp", "name": "WhatsApp", "description": "通过 Fish 内置 WhatsApp 桥接使用 WhatsApp。",
        "intro": "启动 WhatsApp 桥接并在首次运行时扫描二维码，然后启用此平台。",
        "docs_url": "https://github.com/tulir/whatsmeow",
        "fields": [
            _field("WHATSAPP_ENABLED", "启用 WhatsApp 桥接", "true", "设置为 true 以启用桥接。",
                   required=True),
            _field("WHATSAPP_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的电话号码",
                   "留空时通过配对批准用户。"),
            _field("WHATSAPP_MODE", "运行模式", "self-chat / bot", advanced=True),
            _field("WHATSAPP_DM_POLICY", "私信策略", "pairing / open", advanced=True),
        ],
    },
    {
        "id": "bluebubbles", "name": "BlueBubbles", "description": "通过 BlueBubbles 服务器使用 iMessage。",
        "intro": "在运行 iMessage 的 Mac 上启动 BlueBubbles Server，暴露其 API，然后填写服务器地址与密码。",
        "docs_url": "https://bluebubbles.app/",
        "fields": [
            _field("BLUEBUBBLES_SERVER_URL", "服务器 URL", "http://127.0.0.1:1234",
                   "BlueBubbles Server 地址。", required=True),
            _field("BLUEBUBBLES_PASSWORD", "服务器密码", "BlueBubbles 密码",
                   "BlueBubbles Server 的访问密码。", required=True, secret=True),
            _field("BLUEBUBBLES_ALLOWED_USERS", "允许的用户 ID", "逗号分隔的邮箱或电话号码",
                   "留空时通过配对批准用户。"),
        ],
    },
    {
        "id": "email", "name": "Email", "description": "通过 IMAP / SMTP 邮箱与 Fish 通信。",
        "intro": "使用专用邮箱。Gmail / Workspace 请创建应用专用密码，并填写 IMAP 与 SMTP 服务器。",
        "docs_url": "https://hermes-agent.nousresearch.com/docs/user-guide/messaging/",
        "fields": [
            _field("EMAIL_ADDRESS", "邮箱地址", "fish@example.com", "机器人使用的邮箱地址。", required=True),
            _field("EMAIL_PASSWORD", "邮箱密码 / 应用专用密码", "粘贴邮箱密码",
                   "建议使用应用专用密码。", required=True, secret=True),
            _field("EMAIL_IMAP_HOST", "IMAP 服务器", "imap.gmail.com", "接收邮件的 IMAP 主机。",
                   required=True),
            _field("EMAIL_SMTP_HOST", "SMTP 服务器", "smtp.gmail.com", "发送邮件的 SMTP 主机。",
                   required=True),
            _field("EMAIL_HOME_ADDRESS", "默认收件地址", "owner@example.com", advanced=True),
        ],
    },
    {
        "id": "sms", "name": "SMS (Twilio)", "description": "通过 Twilio 收发短信。",
        "intro": "在 Twilio 控制台获取 Account SID、Auth Token，以及一个可发送短信的电话号码。",
        "docs_url": "https://www.twilio.com/console",
        "fields": [
            _field("TWILIO_ACCOUNT_SID", "Account SID", "AC...", "Twilio Account SID。", required=True),
            _field("TWILIO_AUTH_TOKEN", "Auth Token", "粘贴 Twilio Auth Token",
                   "Twilio Auth Token。", required=True, secret=True),
            _field("TWILIO_PHONE_NUMBER", "Twilio 电话号码", "+15551234567",
                   "发送短信使用的电话号码。", required=True),
        ],
    },
    {
        "id": "webhook", "name": "Webhook / API", "description": "通过本机 HTTP Webhook 触发 Fish 对话。",
        "intro": "Fish 内置 HTTP webhook 适配器：其他工具（GitHub、GitLab、自定义脚本）可以向本机端点发送消息。",
        "docs_url": "",
        "fields": [
            _field("WEBHOOK_AUTH_KEY", "认证密钥（可选）", "任意共享密钥",
                   "请求时在 Authorization 中携带；留空则不校验。"),
            _field("WEBHOOK_PORT", "监听端口（可选）", "8787", "留空使用随机端口。", advanced=True),
        ],
    },
]


def _platform_meta(platform_id: str) -> dict:
    for item in MESSAGING_PLATFORMS:
        if item["id"] == platform_id:
            return item
    raise KeyError(f"unknown messaging platform: {platform_id}")


class MessagingStore:
    """Messaging platform configuration, status, and pairing."""

    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.root = self.home / "connections"
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_file = self.root / "messaging.json"
        self.creds_file = self.root / "messaging_credentials.json"
        self._pairing = None

    @property
    def pairing_store(self):
        if self._pairing is None:
            from .im import PairingStore
            self._pairing = PairingStore(self.home)
        return self._pairing

    def _load_state(self) -> dict:
        if not self.state_file.is_file():
            return {"platforms": {}}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"platforms": {}}
        if not isinstance(data, dict) or not isinstance(data.get("platforms"), dict):
            return {"platforms": {}}
        return data

    def _save_state(self, data: dict) -> None:
        _atomic_write(self.state_file, json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    def _load_creds(self) -> dict:
        if not self.creds_file.is_file():
            return {}
        try:
            data = json.loads(self.creds_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save_creds(self, data: dict) -> None:
        _atomic_write(self.creds_file, json.dumps(data, ensure_ascii=False, indent=2) + "\n", 0o600)

    def _public(self, meta: dict, creds_all: dict, state_all: dict) -> dict:
        pid = meta["id"]
        creds = creds_all.get(pid) or {}
        enabled = bool((state_all.get("platforms", {}).get(pid) or {}).get("enabled", False))
        fields = []
        for f in meta["fields"]:
            saved = f["key"] in creds and str(creds.get(f["key"], "")) != ""
            fields.append({**f, "saved": saved,
                           "value": "" if f.get("secret") else str(creds.get(f["key"], ""))})
        required = [f["key"] for f in meta["fields"] if f.get("required")]
        configured = all(str(creds.get(k, "")) != "" for k in required)
        if not configured:
            state = "not_configured"
        elif not enabled:
            state = "disabled"
        else:
            state = "connected"
        pending = self.pairing_store.list_pending(pid)
        approved = self.pairing_store.list_approved(pid)
        return {
            "id": pid,
            "name": meta["name"],
            "description": meta["description"],
            "intro": meta["intro"],
            "docs_url": meta.get("docs_url") or "",
            "fields": fields,
            "enabled": enabled,
            "configured": configured,
            "state": state,
            "pending": pending,
            "approved": approved,
            "pending_count": len(pending),
        }

    def platforms(self) -> list[dict]:
        creds = self._load_creds()
        state = self._load_state()
        return [self._public(meta, creds, state) for meta in MESSAGING_PLATFORMS]

    def platform(self, platform_id: str) -> dict:
        meta = _platform_meta(platform_id)
        return self._public(meta, self._load_creds(), self._load_state())

    def update_platform(self, platform_id: str, *, enabled: bool | None = None,
                        env: dict | None = None, clear_env: list | None = None) -> dict:
        meta = _platform_meta(platform_id)
        known = {f["key"] for f in meta["fields"]}
        creds_all = self._load_creds()
        creds = dict(creds_all.get(platform_id) or {})
        for key, value in (env or {}).items():
            if key not in known:
                raise ValueError(f"unknown field: {key}")
            text = str(value if value is not None else "").strip()
            if text:
                creds[key] = text
        for key in clear_env or []:
            if key not in known:
                raise ValueError(f"unknown field: {key}")
            creds.pop(key, None)
        creds_all[platform_id] = creds
        self._save_creds(creds_all)
        state = self._load_state()
        platforms = state.setdefault("platforms", {})
        entry = platforms.get(platform_id) if isinstance(platforms.get(platform_id), dict) else {}
        if enabled is not None:
            entry["enabled"] = bool(enabled)
        entry.setdefault("enabled", False)
        platforms[platform_id] = entry
        self._save_state(state)
        return self.platform(platform_id)

    def start_weixin_qr(self, bot_type: str = "3", base_url: str | None = None) -> dict:
        from . import weixin
        return weixin.qr_start(bot_type=bot_type, base_url=base_url)

    def poll_weixin_qr(self, qrcode: str, base_url: str | None = None) -> dict:
        from . import weixin
        result = weixin.qr_status(qrcode, base_url=base_url)
        if result.get("state") != "confirmed":
            return result
        try:
            saved = self.update_platform(
                "weixin",
                env={"WEIXIN_ACCOUNT_ID": result["account_id"],
                     "WEIXIN_TOKEN": result["token"],
                     "WEIXIN_BASE_URL": result.get("base_url") or weixin.ILINK_BASE_URL},
                enabled=True)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:  # keep QR status shape on storage failures
            return {"state": "error", "error": f"{type(exc).__name__}: {exc}"}
        weixin.save_account(self.home, account_id=result["account_id"], token=result["token"],
                            base_url=result.get("base_url") or weixin.ILINK_BASE_URL,
                            user_id=result.get("user_id") or "")
        return {"state": "confirmed", "platform": saved}

    def approve_pairing(self, platform_id: str, user_id: str) -> dict:
        _platform_meta(platform_id)
        if not str(user_id or "").strip():
            raise ValueError("user_id is required")
        if not self.pairing_store.approve_user(platform_id, str(user_id)):
            raise KeyError(f"no pending pairing for user: {user_id}")
        return self.platform(platform_id)

    def revoke_pairing(self, platform_id: str, user_id: str) -> dict:
        _platform_meta(platform_id)
        if not str(user_id or "").strip():
            raise ValueError("user_id is required")
        if not self.pairing_store.revoke(platform_id, str(user_id)):
            raise KeyError(f"no approved user: {user_id}")
        return self.platform(platform_id)
