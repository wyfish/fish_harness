"""r41 (wave 3): PR/worktree, MCP import + connectors, plugin discover index,
Feishu/Lark/QQ adapters, creator draft flow."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"
BUILD = ROOT / "scripts" / "build_desktop_app.sh"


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


class _CaptureServer:
    def __init__(self):
        self.requests = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                server.requests.append({"path": self.path, "body": body,
                                        "headers": dict(self.headers)})
                raw = b'{"code":0,"StatusCode":0,"status":"ok","retcode":0,"data":{"message_id":"m1"}}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


class Wave3BackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.work = self.base / "work"
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        self.api = desktop_api
        self.call = lambda method, path, body=None, query=None: desktop_api.dispatch(
            self.console, method, path, query or {}, body or {})

    @_guarded
    def test_worktree_create_list_remove_and_review_endpoint(self):
        subprocess.run(["git", "init", "-q"], cwd=self.work, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=self.work, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=self.work, check=True)
        (self.work / "README.md").write_text("hello\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.work, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=self.work, check=True)
        wt_path = str(self.base / "wt-r41")
        status, res = self.call("POST", "/worktrees", {"branch": "r41-branch", "path": wt_path})
        self.assertEqual(status, 201, res)
        status, listing = self.call("GET", "/worktrees")
        self.assertEqual(status, 200, listing)
        paths = [str(item.get("path")) for item in listing.get("worktrees", [])]
        self.assertTrue(any(wt_path in p for p in paths), paths)
        status, removed = self.call("DELETE", "/worktrees", query={"path": wt_path})
        self.assertEqual(status, 200, removed)
        status, reviews = self.call("GET", "/reviews")
        self.assertEqual(status, 200, reviews)
        self.assertIn("provider", reviews)
        self.assertIn("available", reviews)
        self.assertIn("items", reviews)

    @_guarded
    def test_mcp_import_and_connector_catalog(self):
        claude = self.base / "claude.json"
        claude.write_text(json.dumps({"mcpServers": {
            "imported-demo": {"command": "echo", "args": ["hi"], "env": {"DEMO": "1"}},
            "imported-http": {"url": "http://127.0.0.1:9999/mcp"},
        }}), encoding="utf-8")
        status, imported = self.call("POST", "/mcp/import", {"source": "claude", "path": str(claude)})
        self.assertEqual(status, 200, imported)
        self.assertIn("imported-demo", imported.get("imported", []))
        self.assertIn("imported-http", imported.get("imported", []))
        status, servers = self.call("GET", "/mcp")
        names = {item.get("name") for item in servers.get("servers", [])}
        self.assertIn("imported-demo", names)
        status, catalog = self.call("GET", "/connectors")
        self.assertEqual(status, 200, catalog)
        ids = {item.get("id") for item in catalog.get("connectors", [])}
        self.assertTrue({"linear", "notion", "feishu", "wecom", "dingtalk"} <= ids)
        status, updated = self.call("POST", "/connectors/linear", {"enabled": True})
        self.assertEqual(status, 200, updated)
        status, again = self.call("GET", "/connectors")
        linear = next(item for item in again["connectors"] if item["id"] == "linear")
        self.assertTrue(linear.get("enabled"))

    @_guarded
    def test_plugin_index_discover_and_install(self):
        src = self.base / "plugin-src" / "index-demo"
        src.mkdir(parents=True)
        (src / "plugin.yaml").write_text("name: index-demo\nversion: 1.0.0\ndescription: indexed plugin\nkind: standalone\n", encoding="utf-8")
        (src / "__init__.py").write_text("def register(ctx):\n    pass\n", encoding="utf-8")
        index = self.base / "plugins-index.json"
        index.write_text(json.dumps({
            "format": 1,
            "plugins": [{"name": "index-demo", "title": "Index Demo",
                         "description": "Demo plugin from local index",
                         "keywords": ["demo", "index"],
                         "versions": [{"version": "1.0.0", "source": {"type": "local", "path": str(src)}}]}],
        }), encoding="utf-8")
        status, added = self.call("POST", "/plugins/indexes", {"name": "local-idx", "location": str(index)})
        self.assertEqual(status, 200, added)
        status, indexes = self.call("GET", "/plugins/indexes")
        self.assertIn("local-idx", indexes.get("indexes", {}))
        status, found = self.call("GET", "/plugins/discover", query={"q": "demo"})
        self.assertEqual(status, 200, found)
        self.assertTrue(any(item.get("name") == "index-demo" for item in found.get("plugins", [])))
        status, installed = self.call("POST", "/plugins/discover/install", {"name": "index-demo"})
        self.assertEqual(status, 201, installed)
        status, plugins = self.call("GET", "/plugins")
        self.assertTrue(any(item.get("name") == "index-demo" for item in plugins))

    @_guarded
    def test_creator_draft_and_save_skill(self):
        status, draft = self.call("POST", "/creator/draft", {
            "kind": "skill", "name": "creator-demo", "description": "Creator skill",
            "instructions": "check the workspace and summarize",
        })
        self.assertEqual(status, 200, draft)
        self.assertIn("SKILL.md", draft.get("files", {}))
        self.assertIn("check the workspace", draft["files"]["SKILL.md"])
        # not written until save
        status, missing = self.call("GET", "/skills/creator-demo")
        self.assertEqual(status, 404, missing)
        status, saved = self.call("POST", "/creator/save", {
            "kind": "skill", "name": "creator-demo", "description": "Creator skill",
            "instructions": "check the workspace and summarize",
        })
        self.assertEqual(status, 201, saved)
        status, detail = self.call("GET", "/skills/creator-demo")
        self.assertEqual(status, 200, detail)
        self.assertIn("check the workspace", detail.get("skill_md", ""))

    @_guarded
    def test_feishu_lark_and_qq_adapters_send_over_http(self):
        server = _CaptureServer()
        self.addCleanup(server.close)
        from fish_harness.im import FeishuAdapter, QQAdapter
        feishu = FeishuAdapter("feishu", webhook_url=server.url + "/feishu-hook")
        res = feishu.send("chat-1", "hello feishu")
        self.assertTrue(res.ok, res)
        self.assertEqual(server.requests[-1]["path"], "/feishu-hook")
        self.assertEqual(server.requests[-1]["body"]["msg_type"], "text")
        self.assertIn("hello feishu", json.dumps(server.requests[-1]["body"], ensure_ascii=False))
        lark = FeishuAdapter("lark", webhook_url=server.url + "/lark-hook")
        self.assertTrue(lark.send("chat-2", "hello lark").ok)
        self.assertEqual(server.requests[-1]["path"], "/lark-hook")
        qq = QQAdapter("qq", base_url=server.url, access_token="T")
        res2 = qq.send("12345", "hello qq", metadata={"group": False})
        self.assertTrue(res2.ok, res2)
        self.assertIn("/send_private_msg", server.requests[-1]["path"])
        self.assertIn("hello qq", json.dumps(server.requests[-1]["body"], ensure_ascii=False))


class Wave3DesktopSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.build = BUILD.read_text(encoding="utf-8")
        self.reviews = (DESKTOP / "ReviewWorktreeViews.swift").read_text(encoding="utf-8") if (DESKTOP / "ReviewWorktreeViews.swift").exists() else ""

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_reviews_and_worktree_page_and_build(self):
        for text in ["struct ReviewsView", "代码审阅", "Worktree", "创建 worktree", "刷新",
                     "reviews()", "worktrees()", "createWorktree", "removeWorktree",
                     "拉取请求", "合并请求"]:
            self.assertIn(text, self.reviews + "\n" + self.client, f"reviews missing {text}")
        self.assertIn("ReviewWorktreeViews.swift", self.build)
        for text in [".reviews", "ReviewsView()", "审阅"]:
            self.assertIn(text, self.app, f"AppSection missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_plugin_discover_creator_connectors_and_mcp_import_client_wiring(self):
        for text in ["发现", "插件索引", "添加索引", "创造模式", "生成草稿", "保存草稿",
                     "连接器", "导入 MCP 配置", "importMcpConfig", "toggleConnector"]:
            self.assertIn(text, self.views, f"Views2 missing {text}")
        for text in ["func pluginIndexes", "func addPluginIndex", "func discoverPlugins",
                     "func installDiscoveredPlugin", "func creatorDraft", "func creatorSave",
                     "func connectorCatalog", "func toggleConnector", "func importMcpConfig",
                     "/plugins/indexes", "/plugins/discover", "/creator/draft", "/creator/save",
                     "/connectors", "/mcp/import"]:
            self.assertIn(text, self.client, f"APIClient missing {text}")
        for text in ["struct PluginIndexRequest", "struct PluginDiscoverItem",
                     "struct CreatorDraftResponse", "struct ConnectorItem",
                     "struct McpImportResponse"]:
            self.assertIn(text, self.models, f"Models missing {text}")


if __name__ == "__main__":
    unittest.main()
