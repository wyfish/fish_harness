import json
import os
import pathlib
import plistlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "dist" / "FishHarness.app"
BINARY = APP / "Contents" / "MacOS" / "FishHarness"
BUILD = ROOT / "scripts" / "build_desktop_app.sh"


class DesktopAppTests(unittest.TestCase):
    """T19: native macOS desktop app bundle (SwiftUI) embedding the fish_harness backend."""

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_a_bundle_structure(self):
        self.assertTrue(APP.is_dir(), "dist/FishHarness.app missing — run scripts/build_desktop_app.sh")
        info = plistlib.loads((APP / "Contents" / "Info.plist").read_bytes())
        self.assertEqual(info["CFBundleIdentifier"], "com.fishharness.desktop")
        self.assertEqual(info["CFBundleExecutable"], "FishHarness")
        self.assertEqual(info["CFBundleShortVersionString"], "0.2.0")
        self.assertTrue(info.get("LSMinimumSystemVersion"))
        self.assertTrue(BINARY.is_file())
        self.assertTrue(os.access(BINARY, os.X_OK))
        self.assertTrue((APP / "Contents" / "Resources" / "AppIcon.icns").is_file())
        embedded = APP / "Contents" / "Resources" / "fish_harness" / "src" / "fish_harness"
        self.assertTrue((embedded / "desktop_backend.py").is_file())
        self.assertTrue((embedded / "desktop_api.py").is_file())
        # Sources shipped (not a binary blob)
        self.assertTrue((ROOT / "desktop" / "FishHarnessApp.swift").is_file())
        self.assertTrue((ROOT / "desktop" / "Views.swift").is_file())
        self.assertTrue((ROOT / "desktop" / "Views2.swift").is_file())
        self.assertTrue((ROOT / "desktop" / "APIClient.swift").is_file())
        self.assertTrue((ROOT / "desktop" / "Info.plist").is_file())

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_b_build_script_reproducible(self):
        self.assertTrue(BUILD.is_file())
        self.assertTrue(os.access(BUILD, os.X_OK))
        proc = subprocess.run(["bash", str(BUILD)], cwd=str(ROOT),
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stderr[-4000:])
        self.assertTrue(BINARY.is_file())
        self.assertTrue(os.access(BINARY, os.X_OK))

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_c_smoke_mode_runs_backend_and_chat(self):
        self.assertTrue(BINARY.is_file(), "app binary missing")
        tmp = tempfile.mkdtemp(prefix="fishapp-")
        try:
            home = os.path.join(tmp, "home")
            project = os.path.join(tmp, "proj")
            os.makedirs(project)
            env = dict(os.environ)
            env["FISH_HARNESS_HOME"] = home
            env["FISH_DESKTOP_CWD"] = project
            proc = subprocess.run([str(BINARY), "--smoke"], capture_output=True,
                                  text=True, timeout=120, env=env)
            self.assertEqual(proc.returncode, 0,
                             proc.stdout[-2000:] + proc.stderr[-2000:])
            lines = [line for line in proc.stdout.splitlines() if line.startswith("SMOKE_OK ")]
            self.assertTrue(lines, proc.stdout[-2000:])
            payload = json.loads(lines[-1][len("SMOKE_OK "):])
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["version"], "0.2.0")
            self.assertEqual(payload["provider"], "echo")
            self.assertEqual(payload["chat"], "echo: smoke")
            self.assertTrue(payload["session_id"])
            self.assertEqual(os.path.realpath(payload["home"]), os.path.realpath(home))
            # backend persisted the session under the given home
            produced = []
            for base, _dirs, files in os.walk(home):
                for name in files:
                    produced.append(os.path.join(base, name))
            self.assertTrue(produced, "backend wrote nothing under FISH_HARNESS_HOME")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
