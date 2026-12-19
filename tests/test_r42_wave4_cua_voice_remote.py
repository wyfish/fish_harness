"""r42 (wave 4): opt-in CUA guard, voice input/TTS adapters, remote device pairing."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import stat
import sys
import tempfile
import types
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


class Wave4BackendTests(unittest.TestCase):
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
    def test_cua_is_opt_in_and_requires_per_app_approval(self):
        status, state = self.call("GET", "/cua/status")
        self.assertEqual(status, 200, state)
        self.assertFalse(state.get("enabled"))
        self.assertIn("preferences", state)
        # disabled: planning denied
        status, denied = self.call("POST", "/cua/plan", {"task": "click OK", "app": "Calendar"})
        self.assertEqual(status, 403, denied)
        status, updated = self.call("POST", "/cua/config", {
            "enabled": True, "show_previews": True, "show_animations": False,
            "allow_system_input": False,
        })
        self.assertEqual(status, 200, updated)
        self.assertTrue(updated["enabled"])
        self.assertFalse(updated["preferences"]["show_animations"])
        status, plan = self.call("POST", "/cua/plan", {"task": "click OK", "app": "Calendar"})
        self.assertEqual(status, 200, plan)
        self.assertFalse(plan.get("app_allowed"))
        self.assertTrue(plan.get("requires_approval"))
        status, perm = self.call("POST", "/cua/permissions", {"app": "Calendar", "allowed": True})
        self.assertEqual(status, 200, perm)
        self.assertTrue(any(item.get("app") == "Calendar" for item in perm.get("saved_apps", [])))
        status, plan2 = self.call("POST", "/cua/plan", {"task": "click OK", "app": "Calendar"})
        self.assertTrue(plan2.get("app_allowed"))
        # dry-run is safe; real execution requires native helper
        status, act = self.call("POST", "/cua/act", {"action": "click", "app": "Calendar", "dry_run": True})
        self.assertEqual(status, 200, act)
        self.assertTrue(act.get("dry_run"))
        status, real = self.call("POST", "/cua/act", {"action": "click", "app": "Calendar", "dry_run": False})
        self.assertIn(status, (403, 501), real)
        status, cleared = self.call("DELETE", "/cua/permissions")
        self.assertEqual(status, 200, cleared)
        self.assertEqual(cleared.get("saved_apps"), [])

    @_guarded
    def test_voice_transcribe_and_tts_command_hooks(self):
        status, cfg = self.call("POST", "/voice/config", {"input_enabled": True, "output_enabled": True})
        self.assertEqual(status, 200, cfg)
        self.assertTrue(cfg.get("input_enabled"))
        transcript_script = self.base / "fake_stt.sh"
        transcript_script.write_text("#!/bin/sh\necho 'hello from stt'\n", encoding="utf-8")
        transcript_script.chmod(transcript_script.stat().st_mode | stat.S_IXUSR)
        tts_script = self.base / "fake_tts.sh"
        tts_log = self.base / "tts.log"
        tts_script.write_text("#!/bin/sh\nprintf '%s' \"$1\" > " + str(tts_log) + "\n", encoding="utf-8")
        tts_script.chmod(tts_script.stat().st_mode | stat.S_IXUSR)
        with mock.patch.dict(os.environ, {"FISH_VOICE_TRANSCRIBE_CMD": str(transcript_script),
                                          "FISH_VOICE_TTS_CMD": str(tts_script)}):
            audio = base64.b64encode(b"fake-audio-bytes").decode()
            status, res = self.call("POST", "/voice/transcribe", {"audio_base64": audio, "filename": "a.wav"})
            self.assertEqual(status, 200, res)
            self.assertEqual(res.get("text"), "hello from stt")
            self.assertEqual(res.get("provider"), "command")
            status, spoken = self.call("POST", "/voice/speak", {"text": "你好 Fish"})
            self.assertEqual(status, 200, spoken)
            self.assertTrue(spoken.get("ok"))
            self.assertEqual(tts_log.read_text(encoding="utf-8"), "你好 Fish")
        status, off = self.call("POST", "/voice/config", {"input_enabled": False, "output_enabled": False})
        self.assertEqual(status, 200, off)
        status, denied = self.call("POST", "/voice/transcribe", {"audio_base64": audio})
        self.assertEqual(status, 403, denied)

    @_guarded
    def test_remote_device_pairing_start_claim_list_and_revoke(self):
        status, start = self.call("POST", "/remote/pair/start", {"name": "iPhone"})
        self.assertEqual(status, 200, start)
        code = start.get("code")
        self.assertTrue(code and len(str(code)) >= 6)
        status, bad = self.call("POST", "/remote/pair/claim", {"code": "wrong", "name": "bad"})
        self.assertEqual(status, 400, bad)
        status, claim = self.call("POST", "/remote/pair/claim", {"code": code, "name": "Web"})
        self.assertEqual(status, 200, claim)
        device_id = claim.get("device", {}).get("id") or claim.get("device_id")
        self.assertTrue(device_id)
        self.assertTrue(claim.get("token"))
        # one-time pairing code
        status, reused = self.call("POST", "/remote/pair/claim", {"code": code, "name": "Again"})
        self.assertEqual(status, 400, reused)
        status, devices = self.call("GET", "/remote/devices")
        self.assertEqual(status, 200, devices)
        self.assertTrue(any(item.get("id") == device_id for item in devices.get("devices", [])))
        status, revoked = self.call("POST", f"/remote/devices/{device_id}/revoke", {})
        self.assertEqual(status, 200, revoked)
        status, after = self.call("GET", "/remote/devices")
        target = next(item for item in after["devices"] if item["id"] == device_id)
        self.assertTrue(target.get("revoked"))
        status, missing = self.call("POST", "/remote/devices/nope/revoke", {})
        self.assertEqual(status, 404, missing)


class Wave4DesktopSourceTests(unittest.TestCase):
    def setUp(self):
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_cua_voice_remote_client_and_models(self):
        for text in ["func cuaStatus", "func updateCUAConfig", "func saveCUAPermission",
                     "func planCUA", "func actCUA", "func voiceConfig", "func voiceTranscribe",
                     "func voiceSpeak", "func remotePairStart", "func remotePairClaim",
                     "func remoteDevices", "func remoteRevoke",
                     "/cua/status", "/cua/config", "/cua/permissions", "/cua/plan", "/cua/act",
                     "/voice/config", "/voice/transcribe", "/voice/speak",
                     "/remote/pair/start", "/remote/pair/claim", "/remote/devices"]:
            self.assertIn(text, self.client, f"APIClient missing {text}")
        for text in ["struct CUAStatus", "struct CUAPlanResponse", "struct VoiceConfig",
                     "struct VoiceTranscriptResponse", "struct RemotePairStart",
                     "struct RemoteDevice", "struct RemoteDevicesResponse"]:
            self.assertIn(text, self.models, f"Models missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_cua_voice_remote_ui_surface(self):
        for text in ["自动电脑操作", "屏幕录制", "辅助功能", "实时预览", "虚拟指针",
                     "允许系统鼠标键盘", "已保存的应用权限", "语音输入", "语音朗读",
                     "远程连接", "生成配对码", "设备配对", "清除配对", "cuaStatus",
                     "remotePairStart", "remoteDevices"]:
            self.assertIn(text, self.views + "\n" + self.app, f"UI missing {text}")


if __name__ == "__main__":
    unittest.main()
