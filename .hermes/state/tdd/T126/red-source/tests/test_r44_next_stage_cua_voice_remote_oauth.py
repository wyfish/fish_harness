"""r44 (next stage): CUA native helper, OpenAI-compatible voice, remote client transport, OAuth."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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


def _req(url, method="GET", payload=None, headers=None, raw=None):
    headers = dict(headers or {})
    data = raw
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class _MockHTTP:
    def __init__(self, handler_fn):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                outer.requests.append({"method": self.command, "path": self.path,
                                       "headers": dict(self.headers), "body": body})
                status, headers, payload = handler_fn(self.command, self.path,
                                                      dict(self.headers), body)
                self.send_response(status)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = _handle
            do_POST = _handle

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


class NextStageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.work = self.base / "work"
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        self.api = desktop_api
        self.call = lambda method, path, body=None, query=None: desktop_api.dispatch(
            self.console, method, path, query or {}, body or {})

    @_guarded
    def test_cua_native_helper_executes_with_audit_and_tcc_check(self):
        helper_log = self.base / "cua-helper.json"
        helper = self.base / "fake-cua-helper.sh"
        helper.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"check\" ]; then\n"
            "  echo '{\"accessibility\": true, \"screen_recording\": true}'\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"$1\" = \"act\" ]; then\n"
            f"  cat > {helper_log}\n"
            "  echo '{\"ok\": true, \"action\": \"clicked\"}'\n"
            "  exit 0\n"
            "fi\n"
            "echo '{\"error\": \"unknown command\"}'\n"
            "exit 2\n", encoding="utf-8")
        helper.chmod(helper.stat().st_mode | stat.S_IXUSR)
        env = {"FISH_CUA_NATIVE_HELPER": str(helper)}
        with mock.patch.dict(os.environ, env):
            status, status_payload = self.call("GET", "/cua/status")
            self.assertEqual(status, 200, status_payload)
            self.assertTrue(status_payload.get("helper_available"))
            self.assertTrue(status_payload["permissions"]["accessibility"])
            self.assertTrue(status_payload["permissions"]["screen_recording"])
            status, _ = self.call("POST", "/cua/config", {
                "enabled": True, "show_previews": True, "show_animations": True,
                "allow_system_input": False})
            self.assertEqual(status, 200)
            status, _ = self.call("POST", "/cua/permissions", {"app": "Calendar", "allowed": True})
            self.assertEqual(status, 200)
            # no system input permission -> 403
            status, denied = self.call("POST", "/cua/act", {
                "action": "click", "app": "Calendar", "dry_run": False,
                "target": {"x": 10, "y": 20}})
            self.assertEqual(status, 403, denied)
            status, _ = self.call("POST", "/cua/config", {
                "enabled": True, "allow_system_input": True, "show_previews": True,
                "show_animations": True})
            self.assertEqual(status, 200)
            # enabled + allowed + system input + helper -> executes
            status, acted = self.call("POST", "/cua/act", {
                "action": "click", "app": "Calendar", "dry_run": False,
                "target": {"x": 10, "y": 20}})
            self.assertEqual(status, 200, acted)
            self.assertTrue(acted.get("ok"))
            self.assertFalse(acted.get("dry_run"))
            sent = json.loads(helper_log.read_text(encoding="utf-8"))
            self.assertEqual(sent.get("action"), "click")
            self.assertEqual(sent.get("app"), "Calendar")
            audit = self.home / "cua_audit.jsonl"
            self.assertTrue(audit.is_file())
            rows = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines() if line]
            self.assertTrue(any(row.get("action") == "click" and row.get("app") == "Calendar"
                                for row in rows))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FISH_CUA_NATIVE_HELPER", None)
            status, status_off = self.call("GET", "/cua/status")
            self.assertFalse(status_off.get("helper_available"))
            status, no_helper = self.call("POST", "/cua/act", {
                "action": "click", "app": "Calendar", "dry_run": False})
            self.assertEqual(status, 501, no_helper)

    @_guarded
    def test_voice_openai_compatible_provider_stt_tts_without_echoing_key(self):
        def handler(method, path, headers, body):
            if path.endswith("/audio/transcriptions"):
                return 200, {"Content-Type": "application/json"}, json.dumps(
                    {"text": "voice provider ok"}).encode()
            if path.endswith("/audio/speech"):
                return 200, {"Content-Type": "audio/mpeg"}, b"ID3FAKEAUDIO"
            return 404, {"Content-Type": "application/json"}, b'{"error":"not found"}'

        server = _MockHTTP(handler)
        self.addCleanup(server.close)
        secret = "SECRET-KEY-MATERIAL"
        env = {"FISH_VOICE_TEST_KEY": secret}
        with mock.patch.dict(os.environ, env):
            status, cfg = self.call("POST", "/voice/config", {
                "input_enabled": True, "output_enabled": True, "provider": "openai",
                "base_url": server.url, "model": "whisper-1", "tts_model": "tts-1",
                "voice": "alloy", "api_key_env": "FISH_VOICE_TEST_KEY"})
            self.assertEqual(status, 200, cfg)
            self.assertNotIn(secret, json.dumps(cfg))
            self.assertEqual(cfg.get("provider"), "openai")
            self.assertEqual(cfg.get("api_key_env"), "FISH_VOICE_TEST_KEY")
            self.assertNotIn(secret, json.dumps(self.call("GET", "/voice/config")[1]))
            audio = base64.b64encode(b"fake-audio").decode()
            status, res = self.call("POST", "/voice/transcribe", {
                "audio_base64": audio, "filename": "a.wav"})
            self.assertEqual(status, 200, res)
            self.assertEqual(res.get("text"), "voice provider ok")
            self.assertEqual(res.get("provider"), "openai")
            req = server.requests[-1]
            self.assertIn("Bearer " + secret, req["headers"].get("Authorization", ""))
            self.assertIn(b"multipart/form-data", req["body"])
            self.assertIn(b"whisper-1", req["body"])
            status, spoken = self.call("POST", "/voice/speak", {"text": "hello voice"})
            self.assertEqual(status, 200, spoken)
            self.assertTrue(spoken.get("ok"))
            path = pathlib.Path(spoken.get("audio_path", ""))
            self.assertTrue(path.is_file(), spoken)
            self.assertEqual(path.read_bytes(), b"ID3FAKEAUDIO")
            self.assertNotIn(secret, json.dumps(spoken))
            tts_req = server.requests[-1]
            self.assertIn(b"tts-1", tts_req["body"])
            self.assertIn("Bearer " + secret, tts_req["headers"].get("Authorization", ""))

    @_guarded
    def test_remote_client_device_token_transport_over_http(self):
        from fish_harness import webui
        status, start = self.call("POST", "/remote/pair/start", {"name": "desktop"})
        self.assertEqual(status, 200)
        status, claim = self.call("POST", "/remote/pair/claim", {"code": start["code"], "name": "iPhone"})
        self.assertEqual(status, 200, claim)
        token = claim["token"]
        device_id = claim["device_id"]
        console = webui.ConsoleServer(self.home, self.work,
                                      config={"provider": "echo", "model": "echo"},
                                      token="srv-token-r44", require_auth=True)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}/api/v1"
        base_headers = {"X-Fish-Token": "srv-token-r44"}
        try:
            status, raw = _req(base + "/remote/client/status", headers=base_headers)
            self.assertEqual(status, 401, raw)
            headers = dict(base_headers)
            headers["X-Fish-Device-Token"] = token
            status, raw = _req(base + "/remote/client/status", headers=headers)
            self.assertEqual(status, 200, raw)
            self.assertEqual(json.loads(raw)["device"]["id"], device_id)
            status, raw = _req(base + "/remote/client/messages", method="POST",
                               payload={"text": "hello remote"}, headers=headers)
            self.assertEqual(status, 201, raw)
            status, raw = _req(base + "/remote/client/messages", headers=headers)
            self.assertEqual(status, 200, raw)
            rows = json.loads(raw).get("messages", [])
            self.assertTrue(any(row.get("text") == "hello remote" for row in rows), rows)
            status, raw = _req(base + f"/remote/devices/{device_id}/revoke", method="POST",
                               payload={}, headers=base_headers)
            self.assertEqual(status, 200, raw)
            status, raw = _req(base + "/remote/client/status", headers=headers)
            self.assertEqual(status, 403, raw)
        finally:
            console.stop()

    @_guarded
    def test_connector_oauth_start_callback_state_and_token_not_echoed(self):
        captured = {}

        def handler(method, path, headers, body):
            captured["path"] = path
            captured["body"] = body.decode("utf-8", errors="replace")
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {"access_token": "OAUTH-ACCESS-SECRET", "refresh_token": "OAUTH-REFRESH-SECRET",
                 "token_type": "bearer", "expires_in": 3600}).encode()

        server = _MockHTTP(handler)
        self.addCleanup(server.close)
        env = {
            "FISH_OAUTH_LINEAR_CLIENT_ID": "linear-client",
            "FISH_OAUTH_LINEAR_CLIENT_SECRET": "SECRET-KEY-MATERIAL",
            "FISH_OAUTH_LINEAR_AUTH_URL": "https://linear.example/oauth/authorize",
            "FISH_OAUTH_LINEAR_TOKEN_URL": server.url + "/oauth/token",
            "FISH_OAUTH_LINEAR_REDIRECT_URI": "http://127.0.0.1:8765/oauth/callback",
            "FISH_OAUTH_LINEAR_SCOPES": "read,write",
        }
        with mock.patch.dict(os.environ, env):
            status, started = self.call("GET", "/connectors/linear/oauth/start")
            self.assertEqual(status, 200, started)
            url = started.get("authorization_url", "")
            self.assertIn("https://linear.example/oauth/authorize", url)
            self.assertIn("client_id=linear-client", url)
            self.assertIn("response_type=code", url)
            state = started.get("state")
            self.assertTrue(state)
            status, missing = self.call("GET", "/connectors/notion/oauth/start")
            self.assertEqual(status, 400, missing)
            status, bad = self.call("POST", "/connectors/linear/oauth/callback",
                                    {"code": "abc", "state": "wrong"})
            self.assertEqual(status, 400, bad)
            status, done = self.call("POST", "/connectors/linear/oauth/callback",
                                     {"code": "code-123", "state": state})
            self.assertEqual(status, 200, done)
            self.assertTrue(done.get("connected"))
            self.assertNotIn("OAUTH-ACCESS-SECRET", json.dumps(done))
            self.assertNotIn("SECRET-KEY-MATERIAL", json.dumps(done))
            self.assertIn("code=code-123", captured.get("body", ""))
            self.assertIn("client_secret=SECRET-KEY-MATERIAL", captured.get("body", ""))
            token_file = self.home / "connections" / "linear.json"
            self.assertTrue(token_file.is_file())
            mode = token_file.stat().st_mode & 0o777
            self.assertEqual(mode, 0o600)
            stored = json.loads(token_file.read_text(encoding="utf-8"))
            self.assertEqual(stored.get("access_token"), "OAUTH-ACCESS-SECRET")
            status, replay = self.call("POST", "/connectors/linear/oauth/callback",
                                       {"code": "code-123", "state": state})
            self.assertEqual(status, 400, replay)
            status, catalog = self.call("GET", "/connectors")
            linear = next(c for c in catalog["connectors"] if c["id"] == "linear")
            self.assertTrue(linear.get("enabled"))
            self.assertTrue(linear.get("connected"))

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_cua_helper_source_and_app_launch_env(self):
        helper = DESKTOP / "tools" / "cua_helper.swift"
        self.assertTrue(helper.is_file())
        text = helper.read_text(encoding="utf-8")
        for needle in ["AXIsProcessTrusted", "CGPreflightScreenCaptureAccess", "CGEvent",
                       "check", "act"]:
            self.assertIn(needle, text)
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.assertIn("FISH_CUA_NATIVE_HELPER", app)
        build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
        self.assertIn("cua_helper.swift", build)


if __name__ == "__main__":
    unittest.main()
