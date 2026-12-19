"""r46: DeepSeek scenario E2E script + desktop UI wiring + AX/snapshot page regression."""
from __future__ import annotations

import pathlib
import sys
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


class DeepSeekScenarioScriptTests(unittest.TestCase):
    def test_deepseek_scenarios_script_covers_required_paths(self):
        script = ROOT / "scripts" / "e2e" / "deepseek_scenarios_e2e.py"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        for needle in ["stream", "approval", "compact", "concurrent", "invalid",
                       "DEEPSEEK_STREAM", "DEEPSEEK_APPROVAL", "DEEPSEEK_CANCEL",
                       "DEEPSEEK_CONCURRENT_A", "DEEPSEEK_CONCURRENT_B",
                       "SKIP DeepSeek", "DEEPSEEK_API_KEY"]:
            self.assertIn(needle, text, f"deepseek scenario script missing {needle}")


class DesktopCapabilityUITests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.hermes = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.entry = (DESKTOP / "AppEntry.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
        self.oauth_path = DESKTOP / "ConnectorOAuthViews.swift"
        self.oauth = self.oauth_path.read_text(encoding="utf-8") if self.oauth_path.is_file() else ""

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_models_and_api_client_for_cua_voice_oauth_remote_messages(self):
        for needle in ["struct CUAPermissions", "helper_available", "accessibility",
                       "screen_recording", "struct ConnectorOAuthStartResponse",
                       "authorization_url", "struct ConnectorOAuthCallbackResponse",
                       "struct RemoteMessage", "struct RemoteMessagesResponse",
                       "struct RemoteClientStatusResponse"]:
            self.assertIn(needle, self.models, f"Models missing {needle}")
        voice_model = self.models[self.models.find("struct VoiceConfig"):self.models.find("struct VoiceConfig") + 500]
        for needle in ["provider", "base_url", "model", "tts_model", "voice", "api_key_env"]:
            self.assertIn(needle, voice_model, f"VoiceConfig missing {needle}")
        for needle in ["func updateVoiceConfig(inputEnabled: Bool, outputEnabled: Bool, provider: String? = nil",
                       "func connectorOAuthStart", "func connectorOAuthCallback",
                       "func remoteClientStatus", "func remoteClientMessages",
                       "/oauth/start", "/oauth/callback", "/remote/client/status",
                       "/remote/client/messages", "X-Fish-Device-Token"]:
            self.assertIn(needle, self.client, f"APIClient missing {needle}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_cua_voice_remote_ui_closure(self):
        for needle in ["原生 helper", "辅助功能", "屏幕录制", "检查权限",
                       "语音提供商", "OpenAI 兼容", "tts_model", "api_key_env",
                       "保存语音设置", "远程消息", "拉取远程消息", "设备 token"]:
            self.assertIn(needle, self.views2, f"Views2 missing {needle}")
        self.assertIn("ConnectorOAuthViews.swift", self.build)
        for needle in ["struct ConnectorOAuthSheet", "连接器 OAuth 授权", "开始 OAuth 授权",
                       "授权回调", "授权码", "回调地址", "state", "完成授权回调",
                       "connectorOAuthStart", "connectorOAuthCallback"]:
            self.assertIn(needle, self.oauth, f"ConnectorOAuthViews missing {needle}")
        for needle in ["连接器 OAuth 授权", "ConnectorOAuthSheet()"]:
            self.assertIn(needle, self.hermes, f"HermesPages missing {needle}")
        for needle in ["FISH_INITIAL_SECTION", "AppSection(rawValue:"]:
            self.assertIn(needle, self.app + "\n" + self.entry, f"App missing {needle}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_ax_and_snapshot_regression_script(self):
        script = ROOT / "scripts" / "e2e" / "desktop_pages_snapshot_e2e.py"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        for needle in ["FISH_SNAPSHOT_PATH", "FISH_INITIAL_SECTION", "System Events",
                       "plugins", "connections", "gateway", "reviews", "PNG"]:
            self.assertIn(needle, text, f"snapshot script missing {needle}")


if __name__ == "__main__":
    unittest.main()
