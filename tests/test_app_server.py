import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.agent import FishRuntime
from fish_harness.app_server import AppServer
from fish_harness.config import load_config
from fish_harness.providers import MockProvider


class AppServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.root.mkdir()
        self.home.mkdir()
        self.config = load_config(self.root, home=self.home, env={})

    def run_server(self, requests):
        runtime = FishRuntime(self.root, self.config, self.home,
                              provider=MockProvider([{"text": "hello from app-server"}]))
        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()
        server = AppServer(runtime, stdin, stdout)
        server.serve()
        lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        return lines

    def test_initialize_thread_submit_wait_flow(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "thread/start", "params": {"cwd": str(self.root)}},
            {"jsonrpc": "2.0", "id": 3, "method": "thread/wait", "params": {"thread_id": "pending", "timeout": 5}},
        ]
        # first discover thread id from a start-only call
        setup = self.run_server(requests[:2])
        by_id = {line.get("id"): line for line in setup if "id" in line}
        thread_id = by_id[2]["result"]["thread_id"]
        self.assertTrue(thread_id)
        self.assertIn("fish_harness", json.dumps(by_id[1]["result"]))

        requests = [
            {"jsonrpc": "2.0", "id": 2, "method": "thread/start", "params": {"cwd": str(self.root)}},
            {"jsonrpc": "2.0", "id": 4, "method": "thread/submit", "params": {"thread_id": None, "text": "hi"}},
            {"jsonrpc": "2.0", "id": 5, "method": "shutdown", "params": {}},
        ]
        # direct handle test with an in-process server and real submit
        runtime = FishRuntime(self.root, self.config, self.home,
                              provider=MockProvider([{"text": "hello from app-server"}]))
        stdin = io.StringIO()
        stdout = io.StringIO()
        server = AppServer(runtime, stdin, stdout)
        start = server.handle({"jsonrpc": "2.0", "id": 1, "method": "thread/start", "params": {"cwd": str(self.root)}})
        tid = start["result"]["thread_id"]
        server.kernel_listener()
        server.handle({"jsonrpc": "2.0", "id": 2, "method": "thread/submit",
                       "params": {"thread_id": tid, "text": "hi"}})
        wait = server.handle({"jsonrpc": "2.0", "id": 3, "method": "thread/wait",
                              "params": {"thread_id": tid, "timeout": 5}})
        self.assertEqual(wait["result"]["text"], "hello from app-server")
        output = stdout.getvalue()
        self.assertIn("thread/event", output)
        self.assertIn("assistant_message", output)
        self.assertIn("turn_completed", output)
        server.shutdown()

    def test_unknown_method_returns_error(self):
        runtime = FishRuntime(self.root, self.config, self.home, provider=MockProvider([]))
        server = AppServer(runtime, io.StringIO(), io.StringIO())
        response = server.handle({"jsonrpc": "2.0", "id": 9, "method": "nope", "params": {}})
        self.assertIn("error", response)
        server.shutdown()

    def test_threads_list_and_resume(self):
        runtime = FishRuntime(self.root, self.config, self.home, provider=MockProvider([]))
        server = AppServer(runtime, io.StringIO(), io.StringIO())
        tid = server.handle({"jsonrpc": "2.0", "id": 1, "method": "thread/start", "params": {}})["result"]["thread_id"]
        listed = server.handle({"jsonrpc": "2.0", "id": 2, "method": "thread/list", "params": {}})
        self.assertIn(tid, listed["result"]["thread_ids"])
        resumed = server.handle({"jsonrpc": "2.0", "id": 3, "method": "thread/resume",
                                 "params": {"session_id": runtime.sessions.list()[0]}})
        self.assertIn("thread_id", resumed["result"])
        server.shutdown()


if __name__ == "__main__":
    unittest.main()
