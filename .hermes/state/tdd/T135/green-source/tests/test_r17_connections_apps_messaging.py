"""r17: Hermes-style Connections — app connectors and messaging platforms."""
from __future__ import annotations

import json
import os
import pathlib
import stat
import sys
import tempfile
import types
import unittest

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


class AppConnectorStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"
        self.home.mkdir()

    @_guarded
    def test_catalog_has_hermes_categories_and_apps(self):
        from fish_harness.connections import ConnectionStore, find_app, load_app_catalog

        store = ConnectionStore(self.home)
        payload = store.apps_payload()
        names = [c["name"] for c in payload["categories"]]
        self.assertEqual(names, ["Google", "工作与效率", "设计与内容", "财务", "客户与增长",
                                 "数据与分析", "工程", "旅行与健身", "参考"])
        self.assertGreaterEqual(len(payload["apps"]), 90)
        gmail = find_app("gmail")
        self.assertIsNotNone(gmail)
        self.assertEqual(gmail["name"], "Gmail")
        self.assertEqual(gmail["category"], "google")
        self.assertEqual(gmail["auth"], "token")
        self.assertFalse(gmail["no_sign_in"])
        self.assertTrue(gmail["credential_label"])
        self.assertEqual(find_app("google-calendar")["slug"], find_app("googlecalendar")["slug"])
        aws = find_app("aws-knowledge")
        self.assertIsNotNone(aws)
        self.assertTrue(aws["no_sign_in"])
        self.assertEqual(aws["auth"], "none")

    @_guarded
    def test_connect_accounts_aliases_secrets_and_persistence(self):
        from fish_harness.connections import ConnectionStore

        store = ConnectionStore(self.home)
        with self.assertRaises(KeyError):
            store.connect_app("no-such-app", credentials={"token": "x"})
        with self.assertRaises(ValueError):
            store.connect_app("gmail", credentials={})
        with self.assertRaises(ValueError):
            store.connect_app("gmail", credentials={"token": "   "})

        first = store.connect_app("gmail", credentials={"token": "secret-token-1"})
        self.assertEqual(first["slug"], "gmail")
        self.assertEqual(first["alias"], "Gmail")
        self.assertTrue(first["configured"])
        self.assertNotIn("secret-token-1", json.dumps(first))
        second = store.connect_app("gmail", alias="Gmail", credentials={"token": "secret-token-2"})
        self.assertEqual(second["alias"], "Gmail 2")
        self.assertNotEqual(first["id"], second["id"])

        local = store.connect_app("aws-knowledge", alias="AWS 文档")
        self.assertEqual(local["slug"], "aws-knowledge")
        self.assertEqual(local["credential_fields"], [])

        rows = store.accounts("gmail")
        self.assertEqual([a["id"] for a in rows], [first["id"], second["id"]])
        renamed = store.rename_account(first["id"], "工作邮箱")
        self.assertEqual(renamed["alias"], "工作邮箱")
        with self.assertRaises(ValueError):
            store.rename_account(first["id"], "  ")

        creds_file = self.home / "connections" / "app_credentials.json"
        self.assertTrue(creds_file.is_file())
        self.assertEqual(stat.S_IMODE(os.stat(creds_file).st_mode), 0o600)
        raw = json.loads(creds_file.read_text(encoding="utf-8"))
        self.assertEqual(raw[first["id"]]["token"], "secret-token-1")

        reopened = ConnectionStore(self.home)
        self.assertEqual(len(reopened.accounts("gmail")), 2)
        removed = reopened.disconnect_app(first["id"], slug="gmail")
        self.assertEqual(removed["id"], first["id"])
        self.assertEqual(len(reopened.accounts("gmail")), 1)
        raw = json.loads(creds_file.read_text(encoding="utf-8"))
        self.assertNotIn(first["id"], raw)
        with self.assertRaises(KeyError):
            reopened.disconnect_app(first["id"])
        self.assertEqual(json.loads((self.home / "connections" / "apps.json").read_text())[0]["slug"],
                         "gmail")


class MessagingStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"
        self.home.mkdir()

    @_guarded
    def test_platform_catalog_fields_and_state_transitions(self):
        from fish_harness.connections import MessagingStore

        store = MessagingStore(self.home)
        platforms = store.platforms()
        ids = [p["id"] for p in platforms]
        for expected in ("telegram", "discord", "slack", "matrix", "signal", "whatsapp",
                         "email", "sms", "webhook"):
            self.assertIn(expected, ids)
        telegram = store.platform("telegram")
        self.assertEqual(telegram["state"], "not_configured")
        self.assertFalse(telegram["configured"])
        self.assertFalse(telegram["enabled"])
        token_field = next(f for f in telegram["fields"] if f["key"] == "TELEGRAM_BOT_TOKEN")
        self.assertTrue(token_field["required"])
        self.assertTrue(token_field["secret"])
        self.assertFalse(token_field["saved"])

        saved = store.update_platform("telegram", env={"TELEGRAM_BOT_TOKEN": "123:secret-token"},
                                      enabled=False)
        self.assertTrue(saved["configured"])
        self.assertEqual(saved["state"], "disabled")
        field = next(f for f in saved["fields"] if f["key"] == "TELEGRAM_BOT_TOKEN")
        self.assertTrue(field["saved"])
        self.assertEqual(field["value"], "")
        self.assertNotIn("123:secret-token", json.dumps(saved))

        enabled = store.update_platform("telegram", enabled=True)
        self.assertEqual(enabled["state"], "connected")
        self.assertTrue(enabled["enabled"])
        disabled = store.update_platform("telegram", enabled=False)
        self.assertEqual(disabled["state"], "disabled")

        creds_file = self.home / "connections" / "messaging_credentials.json"
        self.assertEqual(stat.S_IMODE(os.stat(creds_file).st_mode), 0o600)
        reopened = MessagingStore(self.home)
        self.assertEqual(reopened.platform("telegram")["state"], "disabled")

        cleared = reopened.update_platform("telegram", clear_env=["TELEGRAM_BOT_TOKEN"])
        self.assertEqual(cleared["state"], "not_configured")
        self.assertFalse(next(f for f in cleared["fields"] if f["key"] == "TELEGRAM_BOT_TOKEN")["saved"])
        with self.assertRaises(ValueError):
            reopened.update_platform("telegram", env={"NOPE": "x"})
        with self.assertRaises(ValueError):
            reopened.update_platform("telegram", clear_env=["NOPE"])
        with self.assertRaises(KeyError):
            reopened.platform("pigeon")

    @_guarded
    def test_messaging_pairing_approve_and_revoke(self):
        from fish_harness.connections import MessagingStore
        from fish_harness.im import PairingStore

        store = MessagingStore(self.home)
        pairing = PairingStore(self.home)
        code = pairing.generate_code("telegram", "7712345", "Bee")
        self.assertTrue(code)
        pending = store.platform("telegram")["pending"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["user_id"], "7712345")
        self.assertEqual(pending[0]["user_name"], "Bee")
        self.assertTrue(pending[0]["request_id"])
        self.assertEqual(store.platform("telegram")["pending_count"], 1)

        approved = store.approve_pairing("telegram", "7712345")
        self.assertEqual(approved["pending"], [])
        self.assertEqual(approved["approved"][0]["user_id"], "7712345")
        self.assertEqual(approved["approved"][0]["user_name"], "Bee")
        self.assertTrue(pairing.is_approved("telegram", "7712345"))
        with self.assertRaises(KeyError):
            store.approve_pairing("telegram", "404")
        with self.assertRaises(ValueError):
            store.approve_pairing("telegram", "")

        revoked = store.revoke_pairing("telegram", "7712345")
        self.assertEqual(revoked["approved"], [])
        self.assertFalse(pairing.is_approved("telegram", "7712345"))
        with self.assertRaises(KeyError):
            store.revoke_pairing("telegram", "7712345")


class ConnectionsAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_apps_api_connect_rename_disconnect_masks_tokens(self):
        status, payload = self.call("GET", "/connections/apps")
        self.assertEqual(status, 200)
        self.assertEqual(payload["categories"][0]["name"], "Google")
        self.assertIn("gmail", [a["slug"] for a in payload["apps"]])
        status, payload = self.call("POST", "/connections/apps/gmail/connect",
                                    {"alias": "工作邮箱", "credentials": {"token": "top-secret-token"}})
        self.assertEqual(status, 201)
        account_id = payload["id"]
        self.assertEqual(payload["alias"], "工作邮箱")
        self.assertNotIn("top-secret-token", json.dumps(payload))
        status, listing = self.call("GET", "/connections/apps")
        self.assertEqual(status, 200)
        self.assertEqual(listing["accounts"][0]["id"], account_id)
        self.assertNotIn("top-secret-token", json.dumps(listing))
        status, renamed = self.call("POST",
                                    f"/connections/apps/gmail/accounts/{account_id}/rename",
                                    {"alias": "老板邮箱"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["alias"], "老板邮箱")
        status, disconnected = self.call("POST", "/connections/apps/gmail/disconnect",
                                         {"account_id": account_id})
        self.assertEqual(status, 200)
        self.assertTrue(disconnected["ok"])
        status, listing = self.call("GET", "/connections/apps")
        self.assertEqual(listing["accounts"], [])
        status, error = self.call("POST", "/connections/apps/gmail/connect", {"credentials": {}})
        self.assertEqual(status, 400)
        status, error = self.call("POST", "/connections/apps/unknown/connect",
                                  {"credentials": {"token": "x"}})
        self.assertEqual(status, 404)
        status, local = self.call("POST", "/connections/apps/aws-knowledge/connect", {"alias": "AWS"})
        self.assertEqual(status, 201)
        self.assertEqual(local["slug"], "aws-knowledge")

    @_guarded
    def test_messaging_api_save_toggle_clear_and_pairing(self):
        status, payload = self.call("GET", "/connections/messaging")
        self.assertEqual(status, 200)
        self.assertIn("telegram", [p["id"] for p in payload["platforms"]])
        status, platform = self.call("PUT", "/connections/messaging/telegram",
                                     {"enabled": False,
                                      "env": {"TELEGRAM_BOT_TOKEN": "999:bot-secret"}})
        self.assertEqual(status, 200)
        self.assertEqual(platform["state"], "disabled")
        self.assertNotIn("999:bot-secret", json.dumps(platform))
        status, platform = self.call("PUT", "/connections/messaging/telegram",
                                     {"enabled": True,
                                      "env": {"TELEGRAM_ALLOWED_USERS": "1001,1002"}})
        self.assertEqual(status, 200)
        self.assertEqual(platform["state"], "connected")
        self.assertEqual(next(f for f in platform["fields"]
                              if f["key"] == "TELEGRAM_ALLOWED_USERS")["value"], "1001,1002")
        status, platform = self.call("PUT", "/connections/messaging/telegram",
                                     {"clear_env": ["TELEGRAM_ALLOWED_USERS"]})
        self.assertEqual(status, 200)
        self.assertEqual(next(f for f in platform["fields"]
                              if f["key"] == "TELEGRAM_ALLOWED_USERS")["value"], "")
        status, error = self.call("PUT", "/connections/messaging/telegram", {"env": {"BOGUS": "1"}})
        self.assertEqual(status, 400)
        status, error = self.call("PUT", "/connections/messaging/pigeon", {"enabled": True})
        self.assertEqual(status, 404)

        from fish_harness.im import PairingStore
        PairingStore(self.home).generate_code("telegram", "42", "Ada")
        status, platform = self.call("GET", "/connections/messaging/telegram")
        self.assertEqual(platform["pending"][0]["user_id"], "42")
        status, platform = self.call("POST", "/connections/messaging/telegram/pairing/approve",
                                     {"user_id": "42"})
        self.assertEqual(status, 200)
        self.assertEqual(platform["pending"], [])
        self.assertEqual(platform["approved"][0]["user_name"], "Ada")
        status, platform = self.call("POST", "/connections/messaging/telegram/pairing/revoke",
                                     {"user_id": "42"})
        self.assertEqual(status, 200)
        self.assertEqual(platform["approved"], [])
        status, error = self.call("POST", "/connections/messaging/telegram/pairing/approve",
                                  {"user_id": "missing"})
        self.assertEqual(status, 404)


class ConnectionsUITests(unittest.TestCase):
    def setUp(self):
        self.pages = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "ConnectionsViews.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_connections_tabs_and_hermes_ui_copy(self):
        for text in ["struct ConnectionsView", "ConnectionsWorkspaceView",
                     '"已连接"', '"推荐连接"']:
            self.assertIn(text, self.pages)
        for text in [
            "应用", "消息平台", "搜索连接", "添加 MCP 服务器", "所有类别", "全部状态",
            "已连接", "未连接", "查看全部", "已在上方列出", "没有匹配的连接", "清除全部",
            "搜索消息平台…", "已设置", "未设置", "管理", "设置", "需要设置", "已禁用",
            "账户", "+ 添加其他账户", "重命名", "断开连接", "连接于", "在你重新连接之前",
            "配对请求", "已批准用户", "批准", "撤销", "高级选项", "获取你的凭据",
            "已保存（留空不修改）", "正在保存…", "启用", "清除",
        ]:
            self.assertIn(text, self.views, f"ConnectionsViews missing {text}")
        self.assertIn('"$ROOT/desktop/ConnectionsViews.swift"', self.build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_connections_models_api_and_sheet_flows(self):
        for text in ["ConnectorCategory", "ConnectorApp", "ConnectorAccount",
                     "ConnectionsAppsResponse", "MessagingField", "MessagingUser",
                     "MessagingPlatform", "MessagingPlatformsResponse"]:
            self.assertIn(text, self.models, f"Models missing {text}")
        for text in ["connectionsApps", "connectApp", "disconnectApp", "renameAppAccount",
                     "messagingPlatforms", "updateMessagingPlatform",
                     "approveMessagingPairing", "revokeMessagingPairing"]:
            self.assertIn(text, self.client, f"APIClient missing {text}")
        for text in ["AppConnectionSheet", "MessagingPlatformSheet", "ConnectionsWorkspaceView",
                     "selectedApp", "selectedPlatform", "onChanged", "model.select(.mcp)",
                     "model.select(.models)", "ConnectorLogoView"]:
            self.assertIn(text, self.views, f"ConnectionsViews missing {text}")


if __name__ == "__main__":
    unittest.main()
