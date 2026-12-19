"""r24: persistent terminal panel + composer steer queue + appearance/keybindings settings."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import time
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


class TerminalAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        manager = getattr(desktop_api, "_TERMINALS", None)
        if manager is not None:
            self.addCleanup(manager.close_all)

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_terminal_persistent_io_resize_close_and_guards(self):
        code, created = self.call("POST", "/terminals", {"shell": "/bin/sh", "cols": 90, "rows": 24})
        self.assertEqual(code, 201, created)
        tid = created["id"]
        self.assertTrue(created["alive"])
        self.assertEqual(created["shell"], "/bin/sh")
        self.assertEqual(created["cols"], 90)
        self.assertEqual(created["rows"], 24)
        cursor = created.get("cursor") or 0

        code, listing = self.call("GET", "/terminals")
        self.assertEqual(code, 200)
        self.assertEqual([item["id"] for item in listing["terminals"]], [tid])
        self.assertTrue(listing["terminals"][0]["alive"])

        code, ok = self.call("POST", f"/terminals/{tid}/input", {"text": "echo FISH_TERM_OK\n"})
        self.assertEqual(code, 200)
        self.assertTrue(ok["ok"])
        collected = ""
        deadline = time.time() + 6
        while time.time() < deadline:
            code, snap = self.call("GET", f"/terminals/{tid}", query={"since": str(cursor)})
            self.assertEqual(code, 200)
            collected += snap.get("output") or ""
            cursor = snap.get("cursor") or cursor
            if "FISH_TERM_OK" in collected:
                break
            time.sleep(0.05)
        self.assertIn("FISH_TERM_OK", collected)

        # Incremental polling with the latest cursor does not replay old output.
        code, tail = self.call("GET", f"/terminals/{tid}", query={"since": str(cursor)})
        self.assertEqual(code, 200)
        self.assertEqual(tail.get("output") or "", "")
        self.assertEqual(tail.get("cursor"), cursor)

        code, resized = self.call("POST", f"/terminals/{tid}/resize", {"cols": 120, "rows": 40})
        self.assertEqual(code, 200)
        self.assertTrue(resized["ok"])
        code, snap = self.call("GET", f"/terminals/{tid}")
        self.assertEqual(code, 200)
        self.assertEqual(snap["cols"], 120)
        self.assertEqual(snap["rows"], 40)

        code, closed = self.call("DELETE", f"/terminals/{tid}")
        self.assertEqual(code, 200)
        self.assertTrue(closed["ok"])
        code, missing = self.call("GET", f"/terminals/{tid}")
        self.assertEqual(code, 404)
        code, missing = self.call("POST", f"/terminals/{tid}/input", {"text": "ls\n"})
        self.assertEqual(code, 404)
        code, listing = self.call("GET", "/terminals")
        self.assertEqual(code, 200)
        self.assertEqual(listing["terminals"], [])

        code, error = self.call("GET", "/terminals/missing")
        self.assertEqual(code, 404)
        code, error = self.call("POST", "/terminals", {"shell": "/bin/not-a-shell"})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/terminals", {"cwd": "../"})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/terminals", {"cwd": "does-not-exist"})
        self.assertEqual(code, 400)
        code, error = self.call("POST", f"/terminals/{tid}/input", {})
        self.assertEqual(code, 404)
        code, created2 = self.call("POST", "/terminals", {"shell": "/bin/sh"})
        self.assertEqual(code, 201)
        tid2 = created2["id"]
        code, error = self.call("POST", f"/terminals/{tid2}/input", {})
        self.assertEqual(code, 400)
        code, error = self.call("POST", f"/terminals/{tid2}/resize", {"cols": "x", "rows": 20})
        self.assertEqual(code, 400)
        code, closed = self.call("POST", f"/terminals/{tid2}/close", {})
        self.assertEqual(code, 200)


class TerminalAndSettingsSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.appearance = (DESKTOP / "AppearanceSettingsView.swift").read_text(encoding="utf-8")
        self.palette = (DESKTOP / "CommandPaletteView.swift").read_text(encoding="utf-8")
        self.api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")
        self.terminals = (ROOT / "src/fish_harness/terminals.py").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts/build_desktop_app.sh").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_terminal_models_client_and_ui(self):
        for text in ["struct TerminalSnapshot", "struct TerminalListResponse", "var cursor: Int?",
                     "var alive: Bool?", "var exit_code: Int?"]:
            self.assertIn(text, self.models)
        for text in ["func createTerminal", "func terminalSnapshot", "func terminalInput",
                     "func resizeTerminal", "func closeTerminal", "/terminals"]:
            self.assertIn(text, self.client)
        for text in ["terminalId", "terminalOutput", "terminalCursor", "terminalAlive", "terminalInput",
                     "startTerminal", "pollTerminalOnce", "pollTerminalLoop", "sendTerminalInput",
                     "interruptTerminal", "restartTerminal", "closeTerminal", "clearTerminalOutput"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")
        for text in ['("terminal", "终端", "切换到终端")', "case \"terminal\": terminalPane",
                     "terminalPane", "终端运行中", "发送中断（Ctrl-C）", "重启终端", "清空终端",
                     "关闭终端", "启动终端", "pollTerminalLoop", "TerminalSurface(",
                     "model.sendTerminalKeys(keys, tabId: id)", "resizeTerminal(tabId: id", "terminalPane"]:
            self.assertIn(text, self.panel, f"WorkspacePanelViews missing {text}")
        for text in ["class TerminalManager", "pty.openpty", "subprocess.Popen",
                     "def snapshot", "def write", "def resize", "def close", "MAX_BUFFER_CHARS",
                     "terminal cwd escapes workspace", "unsupported shell"]:
            self.assertIn(text, self.terminals, f"terminals.py missing {text}")
        for text in ["_TERMINALS", "def _terminals", '"terminals": _terminals',
                     "terminal is not running", "unknown terminal:"]:
            self.assertTrue(text in self.api, f"desktop_api.py missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_composer_steer_queue_wiring(self):
        for text in ["func steerChat", "steerRun(jobId", "已排队，将在下一步生效",
                     "guard let jobId = activeRunId, chatBusy"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")
        for text in ["if model.chatBusy {", "Task { await model.steerChat() }",
                     "排队发送", "生成中，输入内容将排队引导下一步", "排队引导下一步"]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")
        for text in ["func steerRun", "/steer"]:
            self.assertIn(text, self.client)
        self.assertIn('segs[2] == "steer"', self.api)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_appearance_and_keybindings_settings(self):
        for text in ["final class AppearanceStore", "static let shared",
                     "fish.appearance.theme", "fish.appearance.fontScale",
                     "fish.appearance.interfaceMode", "fish.appearance.commandPaletteKey",
                     "var colorScheme: ColorScheme?", "func resetDefaults",
                     "struct AppearanceSettingsView", "外观与键位", "主题", "跟随系统", "浅色", "深色",
                     "界面字号", "字号缩放", "界面模式", "标准", "简化", "键盘快捷键",
                     "命令面板快捷键", "⌘K", "⌘P", "新建对话", "恢复默认", "KeyBindingRow"]:
            self.assertIn(text, self.appearance, f"AppearanceSettingsView missing {text}")
        for text in ["static var scale: CGFloat", "static var display: Font",
                     "static var ui: Font", "static var mono: Font", "AppearanceStore.shared.fontScale"]:
            self.assertIn(text, self.models, f"Models FishFont missing {text}")
        for text in ["case appearance", "外观与键位", '"paintbrush"',
                     ".environmentObject(appearance)",
                     "KeyEquivalent(Character(appearance.commandPaletteKey))"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")
        for text in ["preferredColorScheme(appearance.colorScheme)",
                     "外观与键位", "interfaceMode != \"simple\"",
                     "AppearanceSettingsView()"]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")
        self.assertIn("设置 · 外观与键位", self.palette)
        self.assertIn('"$ROOT/desktop/AppearanceSettingsView.swift"', self.build)


if __name__ == "__main__":
    unittest.main()
