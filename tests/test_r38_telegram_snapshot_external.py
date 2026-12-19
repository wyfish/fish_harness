"""r38: Telegram Bot API adapter + in-app pixel snapshot capability."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


class FakeTelegramServer:
    def __init__(self):
        self.sent: list[dict] = []
        self.calls: list[str] = []
        self.updates = [{
            "update_id": 100,
            "message": {
                "message_id": 7,
                "from": {"id": 12345, "first_name": "Tester"},
                "chat": {"id": 12345, "type": "private"},
                "text": "hello telegram",
            },
        }]
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send(self, payload):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):  # noqa: N802
                server.calls.append("GET " + self.path)
                base = self.path.split("?", 1)[0]
                if base.endswith("/getUpdates"):
                    self._send({"ok": True, "result": server.updates if "offset=0" in self.path or "offset%3D0" in self.path else []})
                else:
                    self._send({"ok": False, "description": "not found"})

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                server.calls.append("POST " + self.path)
                if "/broken" in self.path:
                    self._send({"ok": False, "description": "not found"})
                elif self.path.endswith("/sendMessage"):
                    server.sent.append(body)
                    self._send({"ok": True, "result": {"message_id": 42, "chat": {"id": body.get("chat_id")}}})
                else:
                    self._send({"ok": False, "description": "not found"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


class TelegramAdapterTests(unittest.TestCase):
    def setUp(self):
        self.server = FakeTelegramServer()
        self.addCleanup(self.server.close)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"

    @_guarded
    def test_poll_send_and_gateway_roundtrip_through_bot_api(self):
        from fish_harness.im import Gateway, TelegramAdapter
        adapter = TelegramAdapter("telegram", token="TEST-TOKEN", base_url=self.server.url)
        result = adapter.send("12345", "manual pong")
        self.assertTrue(result.ok, result)
        self.assertEqual(result.message_id, "42")
        self.assertEqual(self.server.sent[-1]["chat_id"], "12345")
        self.assertEqual(self.server.sent[-1]["text"], "manual pong")

        gateway = Gateway(self.home, config={"gateway": {"allow_all_users": True}})
        gateway.register_adapter(adapter)
        replies = []
        gateway.runner = lambda key, sid, text, source: (replies.append(text) or "reply:" + text, "sess-tg-1")
        count = gateway.run_once()
        self.assertEqual(count, 1)
        self.assertEqual(replies, ["hello telegram"])
        self.assertTrue(any(msg.get("text") == "reply:hello telegram" for msg in self.server.sent))
        self.assertEqual(gateway.routes()[next(iter(gateway.routes()))]["session_id"], "sess-tg-1")
        ledger = (self.home / "gateway" / "delivery.jsonl").read_text(encoding="utf-8")
        self.assertIn('"status": "delivered"', ledger)

    @_guarded
    def test_error_response_is_reported_not_silently_swallowed(self):
        from fish_harness.im import TelegramAdapter
        adapter = TelegramAdapter("telegram", token="TEST-TOKEN", base_url=self.server.url)
        adapter.base_url = self.server.url + "/broken"
        result = adapter.send("12345", "x")
        self.assertFalse(result.ok)
        self.assertTrue(result.error)
        self.assertIn("not found", result.error.lower())


class SnapshotCapabilitySourceTests(unittest.TestCase):
    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_in_app_snapshot_hook_and_telegram_cli_wiring(self):
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        for text in ["FISH_SNAPSHOT_PATH", "bitmapImageRepForCachingDisplay",
                     "cacheDisplay(in:", "representation(using: .png", "captureSnapshotIfRequested"]:
            self.assertIn(text, app, f"FishHarnessApp missing {text}")
        cli = (ROOT / "src" / "fish_harness" / "cli.py").read_text(encoding="utf-8")
        for text in ["TelegramAdapter", 'kind == "telegram"', "TELEGRAM_BOT_TOKEN"]:
            self.assertIn(text, cli, f"cli missing {text}")


if __name__ == "__main__":
    unittest.main()
