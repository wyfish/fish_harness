"""r51: DeepSeek-Harness-style workspace browser in the desktop sidebar."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
sys.path.insert(0, str(ROOT / "src"))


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


class WorkspaceSidebarTests(unittest.TestCase):
    @_guarded
    def test_workspace_store_and_api_support_rename(self):
        from fish_harness.workspaces import WorkspaceStore
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = WorkspaceStore(pathlib.Path(tmp) / "home")
            ws = store.create("Fish", path=tmp)
            self.assertTrue(hasattr(store, "rename"), "WorkspaceStore.rename missing")
            updated = store.rename(ws["id"], "Fish Renamed")
            self.assertEqual(updated["name"], "Fish Renamed")
            self.assertEqual(store.get(ws["id"])["name"], "Fish Renamed")
        api = (ROOT / "src" / "fish_harness" / "desktop_api.py").read_text(encoding="utf-8")
        block = api[api.index("def _workspaces("):api.index("def _cron(")]
        self.assertIn('method == "PUT"', block)
        self.assertIn("store.rename", block)
        self.assertIn('body.get("name")', block)

    @_guarded
    def test_sidebar_contains_workspace_browser(self):
        app = (ROOT / "apps" / "desktop" / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn('aria-label="工作区"', app)
        for needle in ["workspace-browser", "addWorkspace", "未分组", "新建对话", "重命名工作区", "删除工作区",
                       "selectDirectory", "createWorkspace", "openSession"]:
            self.assertIn(needle, app, f"Electron App.tsx missing {needle}")

    @_guarded
    def test_model_and_client_wire_workspaces(self):
        api = (ROOT / "apps" / "desktop" / "src" / "api.ts").read_text(encoding="utf-8")
        chat = (ROOT / "apps" / "desktop" / "src" / "Chat.tsx").read_text(encoding="utf-8")
        self.assertIn("createSession(body: any = {})", api)
        self.assertIn("renameWorkspace(key: string, name: string)", api)
        self.assertIn("moveSessionWorkspace(id: string, workspaceId: string | null)", api)
        for needle in ["workspace_id: ws.id", "api.createWorkspace", "api.renameWorkspace", "api.deleteWorkspace",
                       "api.moveSessionWorkspace", "workspace_id"]:
            combined = (ROOT / "apps" / "desktop" / "src" / "App.tsx").read_text(encoding="utf-8") + "\n" + chat
            self.assertIn(needle, combined, f"Electron workspace wiring missing {needle}")

if __name__ == "__main__":
    unittest.main()
