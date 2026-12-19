"""r45: desktop core module + Swift XCTest + Developer ID signing/notarization pipeline."""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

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


class DesktopModularizationTests(unittest.TestCase):
    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_desktop_core_package_and_xctest_run(self):
        package = DESKTOP / "Core" / "Package.swift"
        self.assertTrue(package.is_file(), "desktop/Core/Package.swift missing")
        core_src = DESKTOP / "Core" / "Sources" / "FishDesktopCore" / "DesktopCore.swift"
        tests_src = DESKTOP / "Core" / "Tests" / "FishDesktopCoreTests" / "DesktopCoreTests.swift"
        self.assertTrue(core_src.is_file())
        self.assertTrue(tests_src.is_file())
        source = core_src.read_text(encoding="utf-8")
        for needle in ["public enum DesktopLogic", "estimateTokenCount", "normalizeProvider",
                       "reasoningLabel", "sessionTitle", "sessionAge"]:
            self.assertIn(needle, source, f"DesktopCore missing {needle}")
        tests = tests_src.read_text(encoding="utf-8")
        self.assertIn("import XCTest", tests)
        self.assertIn("@testable import FishDesktopCore", tests)
        result = subprocess.run(["bash", str(ROOT / "scripts" / "test_desktop.sh")],
                                capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        self.assertIn("Executed", result.stdout + result.stderr)
        self.assertIn("0 failures", result.stdout + result.stderr)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_app_uses_core_and_entry_split(self):
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        entry = (DESKTOP / "AppEntry.swift").read_text(encoding="utf-8")
        session = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")
        build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
        self.assertIn("struct FishHarnessApp: App", entry)
        self.assertIn("enum SmokeRunner", entry)
        self.assertIn("enum Launcher", entry)
        self.assertNotIn("@main", app)
        self.assertIn("FISH_SNAPSHOT_PATH", app)  # AppDelegate stays in the original file
        self.assertIn("DesktopLogic.estimateTokenCount", app)
        self.assertIn("DesktopLogic.normalizeProvider", app)
        self.assertIn("DesktopLogic.reasoningLabel", app)
        self.assertIn("DesktopLogic.sessionTitle", session)
        self.assertIn("DesktopLogic.sessionAge", session)
        self.assertIn('"$ROOT/desktop/AppEntry.swift"', build)
        self.assertIn("desktop/Core/Sources/FishDesktopCore/DesktopCore.swift", build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_signing_notarization_pipeline_and_preflight(self):
        entitlements = DESKTOP / "FishHarness.entitlements"
        self.assertTrue(entitlements.is_file())
        ent_text = entitlements.read_text(encoding="utf-8")
        self.assertIn("com.apple.security.automation.apple-events", ent_text)
        info = (DESKTOP / "Info.plist").read_text(encoding="utf-8")
        self.assertIn("NSMicrophoneUsageDescription", info)
        script = ROOT / "scripts" / "sign_notarize.sh"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        for needle in ["--options runtime", "--timestamp", "--entitlements", "notarytool",
                       "stapler", "spctl", "Developer ID", "security find-identity"]:
            self.assertIn(needle, text, f"sign_notarize missing {needle}")
        env = dict(os.environ)
        env.pop("DEVELOPER_ID_APPLICATION", None)
        env.pop("NOTARY_PROFILE", None)
        result = subprocess.run(["bash", str(script), "--preflight"], capture_output=True,
                                text=True, timeout=60, env=env)
        output = result.stdout + result.stderr
        self.assertIn(result.returncode, (0, 2), output)
        self.assertTrue(any(label in output for label in (
            "SIGNING_PREFLIGHT_READY", "DEVELOPER_ID_MISSING", "NOTARY_CREDENTIALS_MISSING")), output)
        self.assertNotIn("SECRET", output)


if __name__ == "__main__":
    unittest.main()
