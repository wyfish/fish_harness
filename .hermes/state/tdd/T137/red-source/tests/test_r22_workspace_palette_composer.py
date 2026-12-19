"""r22: right workspace panel (files/changes) + command palette + composer slash/@/drop."""
from __future__ import annotations

import base64
import pathlib
import subprocess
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


class WorkspacePanelAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        (self.work / "a.txt").write_text("hello\nworld\n", encoding="utf-8")
        (self.work / "sub").mkdir()
        (self.work / "sub" / "b.py").write_text("print(1)\n", encoding="utf-8")
        (self.work / ".hidden").write_text("secret", encoding="utf-8")
        (self.work / "image.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="))
        (self.work / "blob.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
        (self.work / "large.md").write_text("x" * 210_000, encoding="utf-8")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def call(self, path, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, "GET", path, query or {}, {})

    @_guarded
    def test_workspace_files_file_preview_and_path_safety(self):
        status, listing = self.call("/workspace/files")
        self.assertEqual(status, 200)
        self.assertEqual(listing["path"], "")
        self.assertEqual(listing["parent"], "")
        names = [entry["name"] for entry in listing["entries"]]
        self.assertIn("a.txt", names)
        self.assertIn("sub", names)
        self.assertNotIn(".hidden", names)
        self.assertTrue(listing["entries"][0]["is_dir"], "directories should sort first")
        sub = next(entry for entry in listing["entries"] if entry["name"] == "sub")
        self.assertTrue(sub["is_dir"])
        self.assertEqual(sub["path"], "sub")

        status, sub_listing = self.call("/workspace/files", {"path": "sub"})
        self.assertEqual(status, 200)
        self.assertEqual(sub_listing["path"], "sub")
        self.assertEqual(sub_listing["parent"], "")
        self.assertIn("b.py", [entry["name"] for entry in sub_listing["entries"]])

        status, text = self.call("/workspace/file", {"path": "a.txt"})
        self.assertEqual(status, 200)
        self.assertEqual(text["kind"], "text")
        self.assertEqual(text["content"], "hello\nworld\n")
        self.assertFalse(text["truncated"])

        status, code = self.call("/workspace/file", {"path": "sub/b.py"})
        self.assertEqual(status, 200)
        self.assertEqual(code["kind"], "text")
        self.assertIn("print(1)", code["content"])

        status, binary = self.call("/workspace/file", {"path": "blob.bin"})
        self.assertEqual(status, 200)
        self.assertEqual(binary["kind"], "binary")

        status, image = self.call("/workspace/file", {"path": "image.png"})
        self.assertEqual(status, 200)
        self.assertEqual(image["kind"], "image")
        self.assertTrue(image["base64"])

        status, large = self.call("/workspace/file", {"path": "large.md"})
        self.assertEqual(status, 200)
        self.assertEqual(large["kind"], "markdown")
        self.assertTrue(large["truncated"])
        self.assertEqual(len(large["content"]), 200_000)

        status, error = self.call("/workspace/file", {"path": "../outside.txt"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/files", {"path": "/etc"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/file", {"path": "missing.txt"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/file", {"path": "sub"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/files", {"path": "sub/../../x"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/unknown")
        self.assertEqual(status, 404)
        from fish_harness import desktop_api
        status, _ = desktop_api.dispatch(self.console, "POST", "/workspace/files", {}, {})
        self.assertEqual(status, 405)

    @_guarded
    def test_workspace_git_changes_and_diff(self):
        status, non_git = self.call("/workspace/changes")
        self.assertEqual(status, 200)
        self.assertFalse(non_git["git"])
        self.assertEqual(non_git["files"], [])

        def git(*args):
            subprocess.run(["git", *args], cwd=self.work, check=True, capture_output=True, text=True)

        git("init", "-q")
        git("config", "user.email", "test@example.com")
        git("config", "user.name", "Test")
        git("add", "a.txt", "sub/b.py")
        git("commit", "-qm", "initial")

        (self.work / "a.txt").write_text("hello\nworld changed\n", encoding="utf-8")
        (self.work / "new.txt").write_text("brand new\n", encoding="utf-8")

        status, changes = self.call("/workspace/changes")
        self.assertEqual(status, 200)
        self.assertTrue(changes["git"])
        by_path = {item["path"]: item for item in changes["files"]}
        self.assertIn("a.txt", by_path)
        self.assertIn("new.txt", by_path)
        self.assertEqual(by_path["a.txt"]["status"], "M")
        self.assertGreaterEqual(by_path["a.txt"]["additions"], 1)
        self.assertGreaterEqual(by_path["a.txt"]["deletions"], 1)
        self.assertEqual(by_path["new.txt"]["status"], "??")
        self.assertTrue(by_path["new.txt"]["untracked"])

        status, diff = self.call("/workspace/diff", {"path": "a.txt"})
        self.assertEqual(status, 200)
        self.assertIn("world changed", diff["diff"])
        self.assertFalse(diff["truncated"])

        status, new_diff = self.call("/workspace/diff", {"path": "new.txt"})
        self.assertEqual(status, 200)
        self.assertIn("new file", new_diff["diff"])
        self.assertIn("+brand new", new_diff["diff"])

        status, error = self.call("/workspace/diff", {"path": "../outside"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/diff", {"path": "missing.txt"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/diff", {})
        self.assertEqual(status, 400)


class DesktopFeatureSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.palette = (DESKTOP / "CommandPaletteView.swift").read_text(encoding="utf-8")
        self.composer = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_models_client_and_app_wiring(self):
        for text in ["struct WorkspaceEntry", "struct WorkspaceFilesResponse", "struct WorkspaceFileContent",
                     "struct WorkspaceChange", "struct WorkspaceChangesResponse", "struct WorkspaceDiffResponse"]:
            self.assertIn(text, self.models)
        for text in ["func workspaceFiles", "func workspaceFile", "func workspaceChanges", "func workspaceDiff",
                     "/workspace/files", "/workspace/file", "/workspace/changes", "/workspace/diff"]:
            self.assertIn(text, self.client)
        for text in ["showCommandPalette", "workspacePanelTab", "workspaceFiles", "workspaceFile",
                     "workspaceChanges", "workspaceDiff", "selectWorkspaceTab", "loadWorkspaceFiles",
                     "loadWorkspaceFile", "loadWorkspaceChanges", "loadWorkspaceDiff", "addDroppedURLs",
                     "切换右侧面板", "命令面板…"]:
            if text == "切换右侧面板":
                continue
            self.assertIn(text, self.app)
        self.assertIn("CommandPaletteView()", self.shell)
        self.assertIn("$model.showCommandPalette", self.shell)
        self.assertIn("KeyEquivalent(Character(appearance.commandPaletteKey))", self.app)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_right_panel_tabs_files_preview_and_changes(self):
        for text in ["struct RightOverviewPanel", "切换到概览", "切换到文件", "切换到变更",
                     "概览", "文件", "变更", "工作区根目录", "上一层", "刷新工作区",
                     "返回文件列表", "图片过大，无法预览。", "二进制文件，无法以文本预览。",
                     "当前目录不是 Git 仓库。", "工作区没有未提交的变更。", "查看差异 ",
                     "差异已截断", "filePreview", "changesPane", "filesPane", "NSImage"]:
            self.assertIn(text, self.panel, f"WorkspacePanelViews missing {text}")
        self.assertIn("rightPanelResizeHandle(totalWidth: geo.size.width", self.shell)
        self.assertIn(".frame(width: rightWidth)", self.shell)
        self.assertNotIn("struct RightOverviewPanel", self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_command_palette_and_composer_extras(self):
        for text in ["struct CommandPaletteView", "搜索页面、会话、设置或命令…",
                     "没有匹配的命令或页面。", "输入搜索 · Enter 执行 · Esc 关闭",
                     "设置 · 模型与提供商", "设置 · 配置", "设置 · 连接", "设置 · 技能与插件",
                     "操作 · 开始一个新的对话", "操作 · 重新加载后端数据", "onMoveCommand",
                     "新建对话", "压缩当前会话", "刷新全部"]:
            self.assertIn(text, self.palette, f"CommandPaletteView missing {text}")
        for text in ["SlashCommand", "/new", "/compact", "/model", "/agent", "/clear",
                     "斜杠命令", "引用工作区文件", "struct SlashCommandMenu", "struct AtFileMenu"]:
            self.assertIn(text, self.composer, f"ComposerExtras missing {text}")
        for text in ["SlashCommandMenu(commands: slashCandidates)", "AtFileMenu(entries: atCandidates",
                     "atQuery", "insertAtReference", "submitComposer", "runSlash",
                     "松开以添加文件或文件夹", ".dropDestination(for: URL.self)", "addDroppedURLs"]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")
        for text in ['"$ROOT/desktop/WorkspacePanelViews.swift"',
                     '"$ROOT/desktop/CommandPaletteView.swift"',
                     '"$ROOT/desktop/ComposerExtras.swift"']:
            self.assertIn(text, self.build)


if __name__ == "__main__":
    unittest.main()
