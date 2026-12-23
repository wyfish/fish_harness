"""T11: IM gateway (session key, pairing, authz, router, adapters, ledger) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import im  # type: ignore
except Exception:  # pragma: no cover - RED phase
    im = None


def _gateway(home, project, gateway_cfg=None, runner=None):
    config = {"provider": "echo", "model": "echo", "gateway": gateway_cfg or {}}
    return im.Gateway(home, config=config, runner=runner, cwd=str(project))


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_build_session_key(self):
        self.assertIsNotNone(im, "im module missing")
        dm = im.SessionSource(platform="telegram", chat_id="c1", user_id="u1")
        self.assertEqual(im.build_session_key(dm), "agent:main:telegram:dm:c1")
        group = im.SessionSource(platform="discord", chat_type="group", chat_id="g1", user_id="u2")
        self.assertEqual(im.build_session_key(group), "agent:main:discord:group:g1:u2")
        thread = im.SessionSource(platform="slack", chat_type="channel", chat_id="ch1",
                                  thread_id="ts9", user_id="u3", profile="work")
        self.assertEqual(im.build_session_key(thread),
                         "agent:work:slack:channel:ch1:ts9:u3")

    def test_pairing_store_codes_hashed_and_rate_limited(self):
        self.assertIsNotNone(im, "im module missing")
        store = im.PairingStore(self.home)
        code = store.generate_code("telegram", "u1")
        self.assertRegex(code, r"^\d{6}$")
        raw = (self.home / "pairing" / "telegram-pending.json").read_text()
        self.assertNotIn(f'"{code}"', raw)  # only salted hashes are stored
        self.assertFalse(store.verify("telegram", "000000" if code != "000000" else "111111", "u1"))
        self.assertTrue(store.verify("telegram", code, "u1"))
        self.assertTrue(store.is_approved("telegram", "u1"))
        store.revoke("telegram", "u1")
        self.assertFalse(store.is_approved("telegram", "u1"))
        code2 = store.generate_code("telegram", "u2")
        wrong = "000000" if code2 != "000000" else "111111"
        for _ in range(6):
            store.verify("telegram", wrong, "u2")
        self.assertFalse(store.verify("telegram", code2, "u2"))

    def test_allowlist_blocks_strangers_and_keeps_session(self):
        self.assertIsNotNone(im, "im module missing")
        gw = _gateway(self.home, self.project,
                      {"platforms": {"memory": {"allowed_users": ["u1"]}}})
        adapter = im.MemoryAdapter("memory")
        gw.register_adapter(adapter)
        stranger = adapter.inject("hi", chat_id="c1", user_id="u2")
        self.assertIsNone(gw.handle_message(stranger))
        self.assertEqual(adapter.sent, [])
        first = gw.handle_message(adapter.inject("hello", chat_id="c1", user_id="u1"))
        self.assertEqual(first["text"], "echo: hello")
        sessions = adapter.sent[-1]["text"]
        self.assertEqual(sessions, "echo: hello")
        second = gw.handle_message(adapter.inject("again", chat_id="c1", user_id="u1"))
        self.assertEqual(first["session_id"], second["session_id"])
        reset = gw.handle_message(adapter.inject("/new", chat_id="c1", user_id="u1"))
        self.assertIn("new", reset["text"].lower())
        third = gw.handle_message(adapter.inject("fresh", chat_id="c1", user_id="u1"))
        self.assertNotEqual(third["session_id"], first["session_id"])
        ledger = (self.home / "gateway" / "delivery.jsonl").read_text().strip().splitlines()
        self.assertGreaterEqual(len(ledger), 4)
        self.assertEqual(json.loads(ledger[-1])["status"], "delivered")
        self.assertEqual(len(gw.routes()), 1)

    def test_pairing_flow_without_allowlist(self):
        self.assertIsNotNone(im, "im module missing")
        gw = _gateway(self.home, self.project, {"platforms": {"memory": {}}})
        adapter = im.MemoryAdapter("memory")
        gw.register_adapter(adapter)
        reply = gw.handle_message(adapter.inject("hey", chat_id="c9", user_id="u7"))
        self.assertIn("pairing", reply["text"].lower())
        code = re.search(r"(\d{6})", reply["text"]).group(1)
        self.assertTrue(gw.pair_approve("memory", code))
        again = gw.handle_message(adapter.inject("hey again", chat_id="c9", user_id="u7"))
        self.assertEqual(again["text"], "echo: hey again")

    def test_busy_queue_serializes_same_session(self):
        self.assertIsNotNone(im, "im module missing")
        started = threading.Event()
        release = threading.Event()
        calls = []

        def runner(key, session_id, text, source):
            calls.append((key, session_id, text))
            if text == "one":
                started.set()
                release.wait(5)
            return f"reply:{text}", session_id or "sess-1"

        gw = _gateway(self.home, self.project, {"allow_all_users": True}, runner=runner)
        adapter = im.MemoryAdapter("memory")
        gw.register_adapter(adapter)
        results = {}
        t = threading.Thread(target=lambda: results.setdefault(
            "one", gw.handle_message(adapter.inject("one", chat_id="q", user_id="u"))))
        t.start()
        self.assertTrue(started.wait(3))
        queued = gw.handle_message(adapter.inject("two", chat_id="q", user_id="u"))
        self.assertTrue(queued.get("queued"))
        release.set()
        t.join(5)
        self.assertEqual(results["one"]["text"], "reply:one")
        self.assertEqual([c[2] for c in calls], ["one", "two"])
        self.assertEqual(calls[1][1], "sess-1")
        self.assertEqual([s["text"] for s in adapter.sent], ["reply:one", "reply:two"])

    def test_http_webhook_end_to_end(self):
        self.assertIsNotNone(im, "im module missing")
        gw = _gateway(self.home, self.project, {"allow_all_users": True})
        adapter = im.WebhookAdapter("webhook", auth_key="hook-secret-1")
        gw.register_adapter(adapter)
        port = adapter.start("127.0.0.1", 0)
        try:
            payload = json.dumps({"chat_id": "w1", "user_id": "u1", "text": "ping"}).encode()
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook", data=payload,
                headers={"Content-Type": "application/json",
                         "X-Webhook-Key": "hook-secret-1"}, method="POST")
            with urllib.request.urlopen(request, timeout=5) as response:
                body = json.loads(response.read().decode())
            self.assertEqual(body["reply"], "echo: ping")
            self.assertTrue(body["session_id"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as response:
                self.assertEqual(json.loads(response.read().decode())["ok"], True)
            # Missing/incorrect key must be rejected (fail-closed).
            bad = urllib.request.Request(
                f"http://127.0.0.1:{port}/webhook", data=payload,
                headers={"Content-Type": "application/json"}, method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad, timeout=5)
            self.assertEqual(ctx.exception.code, 401)
        finally:
            adapter.stop()

    def test_filequeue_adapter_run_once(self):
        self.assertIsNotNone(im, "im module missing")
        gw = _gateway(self.home, self.project, {"allow_all_users": True})
        adapter = im.FileQueueAdapter(self.home, "file1")
        gw.register_adapter(adapter)
        inbox = self.home / "gateway" / "file1" / "inbox.jsonl"
        inbox.parent.mkdir(parents=True, exist_ok=True)
        inbox.write_text(json.dumps({"chat_id": "f1", "user_id": "u9", "text": "hello file"}) + "\n")
        processed = gw.run_once()
        self.assertEqual(processed, 1)
        outbox = self.home / "gateway" / "file1" / "outbox.jsonl"
        lines = [json.loads(line) for line in outbox.read_text().strip().splitlines()]
        self.assertEqual(lines[-1]["text"], "echo: hello file")
        self.assertEqual(gw.run_once(), 0)

    def test_cli_gateway_commands(self):
        self.assertIsNotNone(im, "im module missing")
        from fish_harness import cli
        store = im.PairingStore(self.home)
        code = store.generate_code("memory", "u5")
        self.assertEqual(cli.main(["gateway", "pair-approve", "memory", code,
                                   "--home", str(self.home)]), 0)
        self.assertTrue(store.is_approved("memory", "u5"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["gateway", "status", "--json", "--home", str(self.home)]), 0)
        status = json.loads(out.getvalue())
        self.assertIn("adapters", status)
        self.assertIn("routes", status)


if __name__ == "__main__":
    unittest.main()
