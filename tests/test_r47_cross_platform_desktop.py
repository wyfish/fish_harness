"""r47: Hermes-style cross-platform Electron + web renderer desktop refactor."""
from __future__ import annotations

import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APPS = ROOT / "apps" / "desktop"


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


class CrossPlatformDesktopTests(unittest.TestCase):
    @_guarded
    def test_electron_shell_and_backend_process(self):
        self.assertTrue((APPS / "package.json").is_file())
        pkg = json.loads((APPS / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg.get("main"), "electron/main.mjs")
        for name in ("electron", "react", "react-dom", "vite", "typescript"):
            self.assertIn(name, pkg.get("dependencies", {}) or pkg.get("devDependencies", {}),
                          f"missing dependency {name}")
        self.assertIn("build", pkg.get("scripts", {}))
        self.assertIn("test", pkg.get("scripts", {}))
        self.assertIn("smoke", pkg.get("scripts", {}))
        main = (APPS / "electron" / "main.mjs").read_text(encoding="utf-8")
        for needle in ["BrowserWindow", "contextIsolation: true", "nodeIntegration: false",
                       "FISH_CONSOLE_TOKEN", "FISH_CONSOLE_PORT", "--smoke",
                       "ELECTRON_SMOKE_OK", "startBackend", "preload.cjs"]:
            self.assertIn(needle, main, f"main.mjs missing {needle}")
        backend = (APPS / "electron" / "backend.mjs").read_text(encoding="utf-8")
        for needle in ["process.platform", "python.exe", "Resources", "PYTHONPATH",
                       "desktop_backend", "spawn", "FISH_CONSOLE_PORT", "FISH_CONSOLE_TOKEN"]:
            self.assertIn(needle, backend, f"backend.mjs missing {needle}")
        preload = (APPS / "electron" / "preload.cjs").read_text(encoding="utf-8")
        for needle in ["contextBridge", "exposeInMainWorld", "fishDesktop", "ipcRenderer.invoke"]:
            self.assertIn(needle, preload, f"preload.cjs missing {needle}")

    @_guarded
    def test_web_renderer_pages_and_api_client(self):
        sources = list((APPS / "src").rglob("*.tsx")) + list((APPS / "src").rglob("*.ts"))
        app = "\n".join(path.read_text(encoding="utf-8") for path in sources)
        client = (APPS / "src" / "api.ts").read_text(encoding="utf-8")
        main = (APPS / "src" / "main.tsx").read_text(encoding="utf-8")
        html = (APPS / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="root"', html)
        self.assertIn("createRoot", main)
        for needle in ["对话", "会话", "插件", "连接器", "网关", "设置", "远程", "语音",
                       "自动电脑操作", "OAuth", "CUA", "本地后端", "Electron"]:
            self.assertIn(needle, app, f"App.tsx missing {needle}")
        for needle in ["X-Fish-Token", "/api/v1", "overview()", "chat(", "sessions(",
                       "plugins()", "cuaStatus()", "voiceConfig()", "gateway()",
                       "connectorOAuthStart(", "remoteDevices(", "streamRun"]:
            self.assertIn(needle, client, f"api.ts missing {needle}")
        self.assertTrue((APPS / "src" / "styles.css").is_file())
        self.assertTrue((APPS / "vite.config.ts").is_file())
        self.assertTrue((APPS / "tsconfig.json").is_file())

    @_guarded
    def test_packaging_targets_and_ci_matrix(self):
        builder = (APPS / "electron-builder.config.cjs").read_text(encoding="utf-8")
        for needle in ["appId", "productName", "mac", "win", "linux", "dmg", "nsis",
                       "AppImage", "extraResources", "backend"]:
            self.assertIn(needle, builder, f"builder config missing {needle}")
        stage = (APPS / "scripts" / "stage-backend.mjs").read_text(encoding="utf-8")
        for needle in ["fish_harness", "backend", "python", "resources"]:
            self.assertIn(needle, stage, f"stage-backend missing {needle}")
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for needle in ["apps/desktop", "ubuntu-latest", "windows-latest", "macos-14",
                       "npm", "typecheck", "smoke"]:
            self.assertIn(needle, ci, f"ci.yml missing {needle}")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ["Electron", "Linux", "Windows", "apps/desktop", "legacy"]:
            self.assertIn(needle, readme, f"README missing {needle}")


if __name__ == "__main__":
    unittest.main()
