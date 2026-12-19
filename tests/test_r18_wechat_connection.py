"""r18: WeChat (Weixin/WeCom) connections — QR login, iLink adapter, UI."""
from __future__ import annotations

import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"


def _guarded(fn):
    def wrapper(self):
        try:
            fn(self)
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    wrapper.__name__ = fn.__name__
    return wrapper


class MockILink:
    """Local fake of Tencent's iLink Bot API endpoints used by Fish."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests: list[dict] = []
        self.polls: list[dict] = []
        self.qr_statuses = ["wait", "scaned", "confirmed"]
        self.creds = {
            "ilink_bot_id": "bot123@im.bot",
            "bot_token": "wx-secret-token",
            "ilink_user_id": "owner-1",
        }
        self.getupdates_responses = [
            {
                "ret": 0,
                "get_updates_buf": "buf-2",
                "msgs": [
                    {"from_user_id": "peer1", "message_id": "m1", "context_token": "ctx-1",
                     "item_list": [{"type": 1, "text_item": {"text": "你好 Fish"}}]},
                ],
            },
            {"ret": 0, "get_updates_buf": "buf-3", "msgs": []},
        ]
        self.send_ret = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send(self, code: int, payload: dict) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):  # noqa: N802
                with outer.lock:
                    outer.requests.append({"method": "GET", "path": self.path,
                                           "headers": dict(self.headers)})
                if self.path.startswith("/ilink/bot/get_bot_qrcode"):
                    self._send(200, {"qrcode": "qr-abc",
                                     "qrcode_img_content": "https://liteapp.weixin.qq.com/q/test"})
                    return
                if self.path.startswith("/ilink/bot/get_qrcode_status"):
                    if "qr-expired" in self.path:
                        self._send(200, {"status": "expired"})
                        return
                    with outer.lock:
                        status = outer.qr_statuses.pop(0) if outer.qr_statuses else "wait"
                    if status == "confirmed":
                        self._send(200, {"status": "confirmed", **outer.creds})
                    else:
                        self._send(200, {"status": status})
                    return
                self._send(404, {"error": "not found"})

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8") if length else "{}"
                try:
                    data = json.loads(raw)
                except ValueError:
                    data = {}
                with outer.lock:
                    outer.requests.append({"method": "POST", "path": self.path,
                                           "headers": dict(self.headers), "body": data})
                if self.path.startswith("/ilink/bot/getupdates"):
                    with outer.lock:
                        outer.polls.append(data)
                        if outer.getupdates_responses:
                            payload = outer.getupdates_responses.pop(0)
                        else:
                            payload = {"ret": 0, "msgs": [], "get_updates_buf": "buf-end"}
                    self._send(200, payload)
                    return
                if self.path.startswith("/ilink/bot/sendmessage"):
                    msg = data.get("msg") or {}
                    if msg.get("to_user_id") == "fail":
                        self._send(200, {"ret": -1, "errcode": -1, "errmsg": "send rejected"})
                        return
                    self._send(200, {"ret": outer.send_ret, "message_id": "sent-1"})
                    return
                self._send(404, {"error": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class WeixinPlatformTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"
        self.home.mkdir()
        self.ilink = MockILink()
        self.addCleanup(self.ilink.close)

    @_guarded
    def test_weixin_and_wecom_catalog_fields(self):
        from fish_harness.connections import MessagingStore, find_app

        store = MessagingStore(self.home)
        platforms = store.platforms()
        self.assertEqual(platforms[0]["id"], "weixin")
        ids = [p["id"] for p in platforms]
        self.assertIn("wecom", ids)
        self.assertNotIn("model-providers", [c["id"] for c in __import__(
            "fish_harness.connections", fromlist=["load_app_catalog"]).load_app_catalog()["categories"]])
        weixin = store.platform("weixin")
        self.assertIn("微信", weixin["name"])
        self.assertEqual(weixin["state"], "not_configured")
        keys = [f["key"] for f in weixin["fields"]]
        for key in ("WEIXIN_ACCOUNT_ID", "WEIXIN_TOKEN", "WEIXIN_BASE_URL", "WEIXIN_DM_POLICY",
                    "WEIXIN_ALLOWED_USERS", "WEIXIN_HOME_CHANNEL", "WEIXIN_ALLOW_ALL_USERS",
                    "WEIXIN_GROUP_POLICY"):
            self.assertIn(key, keys)
        token = next(f for f in weixin["fields"] if f["key"] == "WEIXIN_TOKEN")
        self.assertTrue(token["required"])
        self.assertTrue(token["secret"])
        wecom = store.platform("wecom")
        self.assertTrue(next(f for f in wecom["fields"] if f["key"] == "WECOM_BOT_ID")["required"])
        self.assertTrue(next(f for f in wecom["fields"] if f["key"] == "WECOM_SECRET")["secret"])

    @_guarded
    def test_weixin_qr_flow_saves_credentials_without_echo(self):
        from fish_harness.connections import MessagingStore

        store = MessagingStore(self.home)
        start = store.start_weixin_qr(base_url=self.ilink.base_url)
        self.assertEqual(start["qrcode"], "qr-abc")
        self.assertEqual(start["url"], "https://liteapp.weixin.qq.com/q/test")
        wait = store.poll_weixin_qr("qr-abc", base_url=self.ilink.base_url)
        self.assertEqual(wait["state"], "waiting")
        scanned = store.poll_weixin_qr("qr-abc", base_url=self.ilink.base_url)
        self.assertEqual(scanned["state"], "scanned")
        confirmed = store.poll_weixin_qr("qr-abc", base_url=self.ilink.base_url)
        self.assertEqual(confirmed["state"], "confirmed")
        platform = confirmed["platform"]
        self.assertEqual(platform["id"], "weixin")
        self.assertEqual(platform["state"], "connected")
        self.assertTrue(platform["enabled"])
        fields = {f["key"]: f for f in platform["fields"]}
        self.assertTrue(fields["WEIXIN_ACCOUNT_ID"]["saved"])
        self.assertEqual(fields["WEIXIN_ACCOUNT_ID"]["value"], "bot123@im.bot")
        self.assertTrue(fields["WEIXIN_TOKEN"]["saved"])
        self.assertEqual(fields["WEIXIN_TOKEN"]["value"], "")
        self.assertEqual(fields["WEIXIN_BASE_URL"]["value"], self.ilink.base_url)
        self.assertNotIn("wx-secret-token", json.dumps(confirmed, ensure_ascii=False))
        account_file = self.home / "weixin" / "accounts" / "bot123@im.bot.json"
        self.assertTrue(account_file.is_file())
        self.assertEqual(stat.S_IMODE(os.stat(account_file).st_mode), 0o600)
        saved = json.loads(account_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["token"], "wx-secret-token")
        self.assertEqual(saved["user_id"], "owner-1")
        creds_file = self.home / "connections" / "messaging_credentials.json"
        self.assertEqual(stat.S_IMODE(os.stat(creds_file).st_mode), 0o600)
        reopened = MessagingStore(self.home).platform("weixin")
        self.assertEqual(reopened["state"], "connected")
        self.assertNotIn("wx-secret-token", json.dumps(reopened, ensure_ascii=False))
        expired = store.poll_weixin_qr("qr-expired", base_url=self.ilink.base_url)
        self.assertEqual(expired["state"], "expired")

    @_guarded
    def test_weixin_adapter_poll_send_and_context_tokens(self):
        from fish_harness.im import Message
        from fish_harness.weixin import WeixinAdapter

        adapter = WeixinAdapter(self.home, "bot123@im.bot", "wx-secret-token",
                                base_url=self.ilink.base_url)
        messages = adapter.poll()
        self.assertEqual(len(messages), 1)
        message = messages[0]
        self.assertIsInstance(message, Message)
        self.assertEqual(message.platform, "weixin")
        self.assertEqual(message.chat_id, "peer1")
        self.assertEqual(message.user_id, "peer1")
        self.assertEqual(message.text, "你好 Fish")
        ctx_file = self.home / "weixin" / "accounts" / "bot123@im.bot.context-tokens.json"
        self.assertEqual(stat.S_IMODE(os.stat(ctx_file).st_mode), 0o600)
        self.assertEqual(json.loads(ctx_file.read_text())["peer1"], "ctx-1")
        sync_file = self.home / "weixin" / "accounts" / "bot123@im.bot.sync.json"
        self.assertEqual(json.loads(sync_file.read_text())["get_updates_buf"], "buf-2")
        second = adapter.poll()
        self.assertEqual(second, [])
        self.assertEqual(self.ilink.polls[0].get("get_updates_buf"), "")
        self.assertEqual(self.ilink.polls[1].get("get_updates_buf"), "buf-2")
        post = next(r for r in self.ilink.requests if r.get("path", "").startswith("/ilink/bot/getupdates"))
        headers = {k.lower(): v for k, v in post["headers"].items()}
        self.assertEqual(headers.get("authorization"), "Bearer wx-secret-token")
        self.assertEqual(headers.get("ilink-app-id"), "bot")

        sent = adapter.send("peer1", "收到")
        self.assertTrue(sent.ok)
        send_req = next(r for r in self.ilink.requests if r.get("path", "").startswith("/ilink/bot/sendmessage"))
        msg = send_req["body"]["msg"]
        self.assertEqual(msg["to_user_id"], "peer1")
        self.assertEqual(msg["context_token"], "ctx-1")
        self.assertEqual(msg["item_list"][0]["type"], 1)
        self.assertEqual(msg["item_list"][0]["text_item"]["text"], "收到")
        failed = adapter.send("fail", "hi")
        self.assertFalse(failed.ok)
        self.assertIn("ret=-1", failed.error)
        empty = adapter.send("peer1", "   ")
        self.assertFalse(empty.ok)


class WeixinAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})
        self.ilink = MockILink()
        self.addCleanup(self.ilink.close)

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_weixin_qr_api_endpoints_and_secret_mask(self):
        status, start = self.call("POST", "/connections/messaging/weixin/qr/start",
                                  {"base_url": self.ilink.base_url})
        self.assertEqual(status, 200)
        self.assertEqual(start["qrcode"], "qr-abc")
        self.assertEqual(start["url"], "https://liteapp.weixin.qq.com/q/test")
        status, first = self.call("POST", "/connections/messaging/weixin/qr/status",
                                  {"qrcode": "qr-abc", "base_url": self.ilink.base_url})
        self.assertEqual(status, 200)
        self.assertEqual(first["state"], "waiting")
        status, second = self.call("POST", "/connections/messaging/weixin/qr/status",
                                   {"qrcode": "qr-abc", "base_url": self.ilink.base_url})
        self.assertEqual(second["state"], "scanned")
        status, third = self.call("POST", "/connections/messaging/weixin/qr/status",
                                  {"qrcode": "qr-abc", "base_url": self.ilink.base_url})
        self.assertEqual(status, 200)
        self.assertEqual(third["state"], "confirmed")
        self.assertEqual(third["platform"]["state"], "connected")
        self.assertNotIn("wx-secret-token", json.dumps(third, ensure_ascii=False))
        status, listing = self.call("GET", "/connections/messaging")
        self.assertEqual(status, 200)
        weixin = next(p for p in listing["platforms"] if p["id"] == "weixin")
        self.assertEqual(weixin["state"], "connected")
        self.assertNotIn("wx-secret-token", json.dumps(listing, ensure_ascii=False))
        status, error = self.call("POST", "/connections/messaging/weixin/qr/status", {})
        self.assertEqual(status, 400)
        status, platform = self.call("PUT", "/connections/messaging/wecom",
                                     {"env": {"WECOM_BOT_ID": "bot-1", "WECOM_SECRET": "wecom-secret"}},
                                     )
        self.assertEqual(status, 200)
        self.assertTrue(platform["configured"])
        self.assertNotIn("wecom-secret", json.dumps(platform, ensure_ascii=False))


class WeixinUITests(unittest.TestCase):
    def setUp(self):
        self.views = (DESKTOP / "ConnectionsViews.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_weixin_qr_ui_and_build_links(self):
        for text in ["QRCodeView", "CoreImage", "CIFilter.qrCodeGenerator",
                     "微信扫码登录", "获取二维码", "刷新二维码", "等待微信扫码…",
                     "已扫码，请在微信中确认…", "二维码已过期，请刷新", "已连接微信",
                     "在浏览器中打开二维码", "startWeixinQR", "pollWeixinQR",
                     "state.platform.id == \"weixin\""]:
            self.assertIn(text, self.views, f"ConnectionsViews missing {text}")
        for text in ["WeixinQRStart", "WeixinQRStatus"]:
            self.assertIn(text, self.models)
        for text in ["startWeixinQR", "pollWeixinQR", "/connections/messaging/weixin/qr/start",
                     "/connections/messaging/weixin/qr/status"]:
            self.assertIn(text, self.client)
        self.assertIn("-framework CoreImage", self.build)


if __name__ == "__main__":
    unittest.main()
