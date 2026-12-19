"""r23 SSE direct stream: /runs/{id}/stream server-sent events and Swift URLSession client."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request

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


def _parse_sse(body: str):
    """Return (event_names, payloads) from an SSE text body."""
    names = []
    payloads = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        event_name = None
        data_lines = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if event_name:
            names.append(event_name)
        if data_lines:
            try:
                payloads.append(json.loads("\n".join(data_lines)))
            except ValueError:
                pass
    return names, payloads


class SSEStreamTests(unittest.TestCase):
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

    @_guarded
    def test_run_event_stream_generator_emits_updates_and_done(self):
        from fish_harness import desktop_api
        code, row = desktop_api.dispatch(self.console, "POST", "/sessions", {}, {"title": "sse gen"})
        self.assertEqual(code, 201)
        sid = row["id"]
        code, handle = desktop_api.dispatch(self.console, "POST", f"/sessions/{sid}/chat/stream",
                                            {}, {"text": "hello sse"})
        self.assertEqual(code, 200)
        job_id = handle["job_id"]
        chunks = list(desktop_api.run_event_stream(job_id, 0))
        body = "".join(chunks)
        self.assertIn("event: update", body)
        self.assertIn("event: done", body)
        names, payloads = _parse_sse(body)
        self.assertIn("update", names)
        self.assertIn("done", names)
        updates = [item for item in payloads if "events" in item]
        self.assertTrue(updates, "no update payloads")
        all_events = [event for item in updates for event in item.get("events", [])]
        types_seen = [event["type"] for event in all_events]
        self.assertGreaterEqual(types_seen.count("assistant_delta"), 2)
        self.assertIn("assistant_message", types_seen)
        self.assertIn("turn_completed", types_seen)
        final = [item for item in payloads if item.get("status") == "completed"]
        self.assertTrue(final, payloads[-1] if payloads else None)
        self.assertEqual(final[-1].get("reply"), "echo: hello sse")
        # The stream ends with a done marker and no extra update after completion.
        self.assertEqual(names[-1], "done")
        with self.assertRaises(KeyError):
            list(desktop_api.run_event_stream("missing-job", 0))

    @_guarded
    def test_http_sse_endpoint_streams_events_and_404(self):
        from fish_harness.webui import ConsoleServer
        from fish_harness import desktop_api

        console = ConsoleServer(self.home, str(self.work),
                                config={"provider": "echo", "model": "echo"},
                                host="127.0.0.1", port=0)
        port = console.start()
        self.addCleanup(console.stop)
        code, row = desktop_api.dispatch(console, "POST", "/sessions", {}, {"title": "sse http"})
        self.assertEqual(code, 201)
        sid = row["id"]
        code, handle = desktop_api.dispatch(console, "POST", f"/sessions/{sid}/chat/stream",
                                            {}, {"text": "hello http sse"})
        self.assertEqual(code, 200)
        job_id = handle["job_id"]
        url = f"http://127.0.0.1:{port}/api/v1/runs/{job_id}/stream?since=0"
        with urllib.request.urlopen(url, timeout=10) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/event-stream", response.headers.get("Content-Type", ""))
            body = response.read().decode("utf-8")
        names, payloads = _parse_sse(body)
        self.assertIn("update", names)
        self.assertIn("done", names)
        updates = [item for item in payloads if "events" in item]
        all_events = [event for item in updates for event in item.get("events", [])]
        self.assertIn("assistant_delta", [event["type"] for event in all_events])
        final = [item for item in payloads if item.get("status") == "completed"]
        self.assertTrue(final)
        self.assertEqual(final[-1].get("reply"), "echo: hello http sse")

        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/runs/missing/stream", timeout=5)
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()

    @_guarded
    def test_desktop_client_uses_sse_not_polling_loop(self):
        client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        webui = (ROOT / "src/fish_harness/webui.py").read_text(encoding="utf-8")
        jobs = (ROOT / "src/fish_harness/stream_jobs.py").read_text(encoding="utf-8")
        api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")

        for text in ["func streamRunEvents", "AsyncThrowingStream<RunStatusResponse, Error>",
                     "session.bytes(for: request)", "bytes.lines", 'hasPrefix("data:")',
                     'hasPrefix(":")', 'hasPrefix("event:")', "/stream?since=", "continuation.yield(status)",
                     "continuation.finish()", "onTermination"]:
            self.assertTrue(text in client, f"APIClient missing SSE piece: {text}")
        for text in ["for try await status in client.streamRunEvents(handle.job_id, since: 0)",
                     "sawTerminal", "流式连接已中断"]:
            self.assertTrue(text in app, f"FishHarnessApp missing SSE piece: {text}")
        self.assertNotIn("Task.sleep(nanoseconds: 120_000_000)", app,
                         "desktop chat must not poll with a 120ms sleep anymore")
        for text in ["_stream_run", "text/event-stream; charset=utf-8", "Cache-Control",
                     "X-Accel-Buffering", "run_event_stream", "/api/v1/runs/", 'endswith("/stream")']:
            self.assertTrue(text in webui, f"webui missing SSE piece: {text}")
        for text in ["def wait", "run_signature", "condition.wait"]:
            self.assertTrue(text in jobs, f"stream_jobs missing SSE waiter: {text}")
        for text in ["def run_event_stream", "event: update", "event: done", ": keepalive"]:
            self.assertTrue(text in api, f"desktop_api missing SSE generator: {text}")


if __name__ == "__main__":
    unittest.main()
