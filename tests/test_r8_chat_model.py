"""T29 (r8): per-session model/provider/reasoning_effort settings persisted in
session logs, applied to chat requests, and passed to OpenAI-compatible payloads.
"""
from __future__ import annotations

import http.server
import json
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))


def _load(module, *names):
    import importlib
    mod = importlib.import_module(f"fish_harness.{module}")
    if not names:
        return mod
    values = []
    for name in names:
        if not hasattr(mod, name):
            raise AssertionError(f"fish_harness.{module}.{name} missing")
        values.append(getattr(mod, name))
    return values[0] if len(names) == 1 else tuple(values)


def api_req(port, method, path, payload=None):
    import urllib.error
    import urllib.request

    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/v1{path}", data=data,
                                     headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode() or "null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or "{}")


class _CaptureHandler(http.server.BaseHTTPRequestHandler):
    captures: list = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {}
        type(self).captures.append({"path": self.path, "payload": payload,
                                    "auth": self.headers.get("Authorization")})
        body = json.dumps({"choices": [{"message": {"content": "remote-ok"}}],
                           "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


class SessionSettingsStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name)

    def test_update_settings_persists_and_fork_copies(self):
        from fish_harness.conversations import ConversationIndex

        index = ConversationIndex(self.home)
        row = index.create(source="desktop", cwd=".", model="m1", provider="p1", title="t")
        sid = row["id"]
        update_settings = getattr(index, "update_settings", None)
        self.assertTrue(callable(update_settings), "ConversationIndex.update_settings missing")
        updated = index.update_settings(sid, model="m2", provider="custom:p1",
                                        reasoning_effort="high")
        self.assertEqual(updated["model"], "m2")
        self.assertEqual(updated["provider"], "custom:p1")
        self.assertEqual(updated["reasoning_effort"], "high")
        detail = index.get(sid)
        self.assertEqual(detail["reasoning_effort"], "high")
        log = index.sessions.open(sid)
        self.assertTrue(any(e.type == "session_settings" for e in log.events))
        settings_fn = getattr(log, "settings", None)
        self.assertTrue(callable(settings_fn), "SessionLog.settings missing")
        self.assertEqual(log.settings()["reasoning_effort"], "high")
        child = index.fork(sid)
        self.assertEqual(child["model"], "m2")
        self.assertEqual(child["provider"], "custom:p1")
        self.assertEqual(child["reasoning_effort"], "high")
        # re-sync from a fresh index still sees settings from the log
        index2 = ConversationIndex(self.home)
        self.assertEqual(index2.get(sid)["reasoning_effort"], "high")

    def test_create_accepts_reasoning_effort(self):
        from fish_harness.conversations import ConversationIndex

        index = ConversationIndex(self.home)
        try:
            row = index.create(source="desktop", model="m1", provider="echo",
                               reasoning_effort="low")
        except TypeError as exc:
            self.fail(f"create does not accept reasoning_effort: {exc}")
        self.assertEqual(row.get("reasoning_effort"), "low")


class ProviderReasoningPayloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name)
        _CaptureHandler.captures = []
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CaptureHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]
        (self.home / "config.json").write_text(json.dumps({
            "model": "base-model", "provider": "custom:fake",
            "providers": {"fake": {"base_url": f"http://127.0.0.1:{self.port}/v1",
                                   "key_env": "FAKE_KEY",
                                   "models": ["base-model", "other-model"],
                                   "api_mode": "chat_completions"}},
        }))

    def test_reasoning_effort_and_model_in_payload(self):
        from fish_harness.providers import build_single_provider

        cfg = {"home": str(self.home), "provider": "custom:fake", "model": "base-model",
               "providers": {"fake": {"base_url": f"http://127.0.0.1:{self.port}/v1",
                                      "models": ["base-model", "other-model"]}},
               "reasoning_effort": "high"}
        provider = build_single_provider(cfg, env={"FAKE_KEY": "k"})
        provider.complete([{"role": "user", "content": "hi"}], [], model="other-model")
        self.assertEqual(len(_CaptureHandler.captures), 1)
        payload = _CaptureHandler.captures[0]["payload"]
        self.assertEqual(payload["model"], "other-model")
        self.assertEqual(payload.get("reasoning_effort"), "high")
        self.assertTrue(_CaptureHandler.captures[0]["path"].endswith("/chat/completions"))

        cfg["reasoning_effort"] = ""
        provider2 = build_single_provider(cfg, env={"FAKE_KEY": "k"})
        provider2.complete([{"role": "user", "content": "hi"}], [])
        payload2 = _CaptureHandler.captures[1]["payload"]
        self.assertNotIn("reasoning_effort", payload2)


class SessionModelApiTests(unittest.TestCase):
    def setUp(self):
        from fish_harness import webui

        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        _CaptureHandler.captures = []
        self.upstream = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CaptureHandler)
        threading.Thread(target=self.upstream.serve_forever, daemon=True).start()
        self.addCleanup(self.upstream.shutdown)
        self.upstream_port = self.upstream.server_address[1]
        (self.home / "config.json").write_text(json.dumps({
            "model": "echo", "provider": "echo",
            "providers": {
                "fake": {"base_url": f"http://127.0.0.1:{self.upstream_port}/v1",
                         "key_env": "FAKE_KEY", "models": ["m-one", "m-two"],
                         "api_mode": "chat_completions"},
                "other": {"base_url": "http://127.0.0.1:9/v1", "key_env": "OTHER_KEY",
                          "models": ["o-one"]},
            },
        }))
        self.console = webui.ConsoleServer(self.home, self.home,
                                           config={"provider": "echo", "model": "echo"})
        self.port = self.console.start("127.0.0.1", 0)
        self.addCleanup(self.console.stop)

    def test_session_settings_endpoint_validation_and_roundtrip(self):
        status, row = api_req(self.port, "POST", "/sessions", {"title": "chat"})
        self.assertEqual(status, 201, row)
        sid = row["id"]
        status, updated = api_req(self.port, "POST", f"/sessions/{sid}/settings",
                                  {"model": "m-two", "provider": "custom:fake",
                                   "reasoning_effort": "high"})
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["model"], "m-two")
        self.assertEqual(updated["provider"], "custom:fake")
        self.assertEqual(updated["reasoning_effort"], "high")

        status, detail = api_req(self.port, "GET", f"/sessions/{sid}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["session"]["reasoning_effort"], "high")
        self.assertEqual(detail["session"]["model"], "m-two")

        status, body = api_req(self.port, "POST", f"/sessions/{sid}/settings",
                               {"reasoning_effort": "extreme"})
        self.assertEqual(status, 400, body)
        status, body = api_req(self.port, "POST", f"/sessions/{sid}/settings",
                               {"provider": "missing-provider"})
        self.assertEqual(status, 400, body)
        status, body = api_req(self.port, "POST", "/sessions/nope/settings",
                               {"model": "x"})
        self.assertEqual(status, 404, body)

    def test_chat_uses_session_model_and_reasoning(self):
        status, reply = api_req(self.port, "POST", "/chat", {
            "text": "hello", "model": "m-one", "provider": "fake",
            "reasoning_effort": "high"})
        self.assertEqual(status, 200, reply)
        self.assertEqual(reply["reply"], "remote-ok")
        sid = reply["session_id"]
        self.assertEqual(len(_CaptureHandler.captures), 1)
        payload = _CaptureHandler.captures[0]["payload"]
        self.assertEqual(payload["model"], "m-one")
        self.assertEqual(payload.get("reasoning_effort"), "high")

        status, detail = api_req(self.port, "GET", f"/sessions/{sid}")
        self.assertEqual(detail["session"]["model"], "m-one")
        self.assertEqual(detail["session"]["provider"], "fake")
        self.assertEqual(detail["session"]["reasoning_effort"], "high")

        status, updated = api_req(self.port, "POST", f"/sessions/{sid}/settings",
                                  {"model": "m-two", "reasoning_effort": "low"})
        self.assertEqual(status, 200, updated)
        status, reply2 = api_req(self.port, "POST", f"/sessions/{sid}/chat", {"text": "again"})
        self.assertEqual(status, 200, reply2)
        self.assertEqual(len(_CaptureHandler.captures), 2)
        payload2 = _CaptureHandler.captures[1]["payload"]
        self.assertEqual(payload2["model"], "m-two")
        self.assertEqual(payload2["reasoning_effort"], "low")

        # per-session override must not mutate the global home config
        status, config = api_req(self.port, "GET", "/config")
        self.assertEqual(config.get("model", "echo"), "echo")
        self.assertEqual(config.get("provider", "echo"), "echo")


if __name__ == "__main__":
    unittest.main()
