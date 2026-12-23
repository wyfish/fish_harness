"""Regression tests for the P0/P1 audit closure (r79).

Covers: fallback routing hardening, live-eval projection, interrupt/cancel +
CLI streaming, durable turn jobs, cost/budgets/quotas, prompt registry and
snapshots, planner/cron retry+dead-letter, memory scoping/TTL + FTS search,
observability taxonomy/metrics, multi-agent durability/worktree/bus/contract,
RBAC/audit/connector tools/webhook inbound and supply-chain checks.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _http(url: str, method: str = "GET", payload=None, headers=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json",
                                              **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return int(response.status), dict(response.headers), response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return int(exc.code), dict(exc.headers), exc.read().decode("utf-8")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()


class FallbackHardeningTests(unittest.TestCase):
    def _provider(self, *, fails=0, partial=False):
        from fish_harness.providers import ProviderResponse

        class P:
            supports_images = False
            max_images = 0
            name = "p"
            model = "configured"

            def __init__(self):
                self.calls = 0
                self.models = []
                self.seen_cancel = None

            def complete(self, messages, tools, model=None, cancel_event=None):
                self.calls += 1
                self.models.append(model)
                if self.calls <= fails:
                    raise RuntimeError("boom")
                return ProviderResponse(text="ok")

            def complete_stream(self, messages, tools, model=None, on_delta=None,
                                on_reasoning=None, cancel_event=None):
                self.calls += 1
                self.models.append(model)
                self.seen_cancel = cancel_event
                if partial and on_delta:
                    on_delta("partial")
                    raise RuntimeError("stream broke after partial output")
                if self.calls <= fails:
                    raise RuntimeError("stream boom")
                if on_delta:
                    on_delta("stream-ok")
                return ProviderResponse(text="stream-ok")

        return P()

    def test_model_is_forwarded_and_circuit_opens_and_recovers(self):
        from fish_harness.models import FallbackProvider

        clock = [10.0]
        primary = self._provider(fails=5)
        backup = self._provider(fails=0)
        fp = FallbackProvider([primary, backup], ["primary", "backup"],
                              failure_threshold=2, cooldown_seconds=30.0,
                              clock=lambda: clock[0])
        fp.complete([{"role": "user", "content": "x"}], [], model="override")
        self.assertEqual(primary.models[0], "override")
        self.assertEqual(fp.used_index, 1)
        fp.complete([{"role": "user", "content": "x"}], [], model="m2")
        self.assertEqual(backup.models[-1], "m2")
        self.assertTrue(fp.circuit_states()[0]["open"])
        calls_before = primary.calls
        fp.complete([{"role": "user", "content": "x"}], [], model="m3")
        self.assertEqual(primary.calls, calls_before, "open circuit should skip primary")
        clock[0] += 31.0
        self.assertFalse(fp.circuit_states()[0]["open"])
        self.assertFalse(fp.circuit_states()[0]["open"])
        # stream model forwarding
        primary2 = self._provider(fails=0)
        fp2 = FallbackProvider([primary2], ["p"])
        fp2.complete_stream([{"role": "user", "content": "x"}], [], model="stream-model",
                            on_delta=lambda _: None)
        self.assertEqual(primary2.models[-1], "stream-model")

    def test_partial_stream_does_not_switch_provider(self):
        from fish_harness.models import FallbackProvider

        first = self._provider(partial=True)
        second = self._provider(fails=0)
        fp = FallbackProvider([first, second], ["first", "second"])
        with self.assertRaises(RuntimeError):
            fp.complete_stream([{"role": "user", "content": "x"}], [], model="m",
                               on_delta=lambda _: None)
        self.assertEqual(second.calls, 0)

    def test_errors_are_bounded(self):
        from fish_harness.models import FallbackProvider

        bad = self._provider(fails=100)
        fp = FallbackProvider([bad], ["bad"], failure_threshold=100,
                              cooldown_seconds=0.0, max_errors=3)
        for _ in range(5):
            with self.assertRaises(RuntimeError):
                fp.complete([{"role": "user", "content": "x"}], [])
        self.assertLessEqual(len(fp.errors), 3)


class ContextEvalProjectionTests(_TmpCase):
    def test_live_eval_does_not_reingest_summary_as_user_markers(self):
        spec = importlib.util.spec_from_file_location("ctx_eval_r79", ROOT / "scripts" / "context_eval.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        from fish_harness.providers import MockProvider

        summary = ("## Goal\ncontinue\n## Constraints & Preferences\n必须保留 API 兼容\n"
                   "Acceptance: all tests must pass\n## Verbatim User Requests\nkeep")
        provider = MockProvider([{"text": summary} for _ in range(4)])
        result = module.run_live_long_horizon_eval(rounds=1, provider=provider, config={})
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["pinned_fact_retention"], 1.0)
        self.assertEqual(result["pinned_facts"], 2)


class InterruptAndCliTests(_TmpCase):
    def test_interrupt_sets_cancel_event_for_inflight_provider(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import ProviderResponse
        from fish_harness.types import Interrupt, UserInput

        started = threading.Event()
        cancelled = threading.Event()

        class Slow:
            supports_images = False
            max_images = 0
            name = "slow"
            model = "slow"

            def complete(self, messages, tools, model=None, cancel_event=None):
                return ProviderResponse(text="ok")

            def complete_stream(self, messages, tools, model=None, on_delta=None,
                                on_reasoning=None, cancel_event=None):
                started.set()
                if cancel_event is not None and cancel_event.wait(8.0):
                    cancelled.set()
                    raise RuntimeError("request cancelled")
                return ProviderResponse(text="too late")

        agent = FishAgent.create(cwd=str(self.project), home=self.home, provider=Slow(),
                                 config={"provider": "slow", "model": "slow",
                                         "stream_responses": True})
        try:
            agent.thread.submit(UserInput("wait"))
            self.assertTrue(started.wait(5))
            begin = time.time()
            agent.thread.submit(Interrupt())
            self.assertTrue(agent.thread.wait_idle(timeout=3))
            elapsed = time.time() - begin
            self.assertTrue(cancelled.wait(1.0), "cancel_event was not propagated")
            events = agent.thread.drain_events()
            self.assertTrue(any(e.type == "turn_aborted" and e.data.get("reason") == "interrupt"
                                for e in events), [e.type for e in events])
            self.assertLess(elapsed, 3.0)
        finally:
            agent.close()

    def test_cli_repl_turn_streams_without_duplicating_final_text(self):
        from fish_harness import cli
        from fish_harness.agent import FishAgent
        from fish_harness.providers import EchoProvider

        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 provider=EchoProvider(),
                                 config={"provider": "echo", "model": "echo",
                                         "stream_responses": True})
        try:
            buffer = io.StringIO()
            state = {"active": False, "approval_pending": False,
                     "approval_answer": None, "interrupted": False}
            with contextlib.redirect_stdout(buffer):
                cli._repl_turn(agent, "hello stream", state, threading.Lock(),
                               queue.Queue(), threading.Event())
            output = buffer.getvalue()
            self.assertIn("echo: hello stream", output)
            self.assertEqual(output.count("echo: hello stream"), 1, output)
        finally:
            agent.close()


class DurableJobsTests(_TmpCase):
    def setUp(self):
        super().setUp()
        from fish_harness.conversations import ConversationIndex
        self.index = ConversationIndex(self.home)
        self.row = self.index.create(source="desktop", cwd=str(self.project),
                                     model="echo", provider="echo")
        self.sid = self.row["id"]
        self.console = SimpleNamespace(cwd=str(self.project))

    def _start(self, manager, text="hi", key=None):
        from fish_harness.providers import EchoProvider
        cfg = {"provider": "echo", "model": "echo", "home": str(self.home),
               "stream_responses": True}
        return manager.start(self.console, self.home, cfg, text, self.sid,
                             provider=EchoProvider(), idempotency_key=key)

    def _wait(self, manager, job_id, timeout=15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            snap = manager.get(job_id, home=self.home)
            if snap and snap["status"] != "running":
                return snap
            time.sleep(0.05)
        raise AssertionError("job did not finish")

    def test_job_persisted_and_reloaded_by_new_manager(self):
        from fish_harness.stream_jobs import TurnJobManager

        manager = TurnJobManager()
        job_id = self._start(manager, "persisted turn")
        snap = self._wait(manager, job_id)
        self.assertEqual(snap["status"], "completed")
        job_file = self.home / "turn_jobs" / f"{job_id}.json"
        self.assertTrue(job_file.is_file())
        self.assertTrue((self.home / "turn_jobs" / f"{job_id}.events.jsonl").is_file())
        fresh = TurnJobManager()
        loaded = fresh.get(job_id, home=self.home)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["status"], "completed")
        self.assertIn("echo: persisted turn", loaded["reply"])
        self.assertTrue(loaded["events"])

    def test_crashed_running_job_recovers_interrupted_and_closes_turn(self):
        from fish_harness.session import SessionStore
        from fish_harness.stream_jobs import TurnJobManager

        log = self.index.sessions.open(self.sid)
        log.append("user_message", text="orphaned")
        log.append("turn_started")
        job_id = "deadbeefcafe"
        job_dir = self.home / "turn_jobs"
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / f"{job_id}.json").write_text(json.dumps({
            "id": job_id, "session_id": self.sid, "status": "running", "reply": "",
            "error": "", "created_at": time.time(), "updated_at": time.time(),
            "event_counter": 1, "idempotency_key": "", "agent": "", "pid": 999999,
        }), encoding="utf-8")
        (job_dir / f"{job_id}.events.jsonl").write_text(json.dumps({
            "seq": 1, "ts": "2026-01-01T00:00:00Z", "type": "turn_started",
            "data": {}}) + "\n", encoding="utf-8")
        manager = TurnJobManager()
        snap = manager.get(job_id, home=self.home)
        self.assertEqual(snap["status"], "interrupted")
        self.assertIn("restarted", snap["error"])
        self.assertTrue(any(ev.get("type") == "turn_aborted" for ev in snap["events"]))
        meta = json.loads((job_dir / f"{job_id}.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "interrupted")
        events = SessionStore(self.home / "sessions").open(self.sid).events
        self.assertEqual(events[-1].type, "turn_aborted")
        self.assertEqual(events[-1].data.get("reason"), "crash_recovered")

    def test_idempotency_key_returns_existing_job(self):
        from fish_harness.stream_jobs import TurnJobManager

        manager = TurnJobManager()
        first = self._start(manager, "once", key="same-key-1")
        self._wait(manager, first)
        second = self._start(manager, "once", key="same-key-1")
        self.assertEqual(second, first)

    def test_cross_process_turn_lock_blocks_concurrent_start(self):
        from fish_harness.platform_utils import file_lock
        from fish_harness.stream_jobs import SessionBusyError, TurnJobManager

        lock_path = self.home / "turn_locks" / f"{self.sid}.lock"
        manager = TurnJobManager()
        with contextlib.ExitStack() as stack:
            locked = stack.enter_context(file_lock(lock_path, blocking=False))
            self.assertTrue(locked)
            with self.assertRaises(SessionBusyError):
                self._start(manager, "blocked")


class CostAndQuotaTests(_TmpCase):
    def test_cost_math_and_budget_status(self):
        from fish_harness.costs import CostLedger, compute_cost_usd

        cfg = {"model_pricing": {"deepseek-*": {"input": 1.0, "output": 2.0}},
               "session_budget_usd": 0.01, "daily_budget_usd": 5.0,
               "agent_budgets": {"alice": 0.5}, "cost_warn_ratio": 0.8}
        cost = compute_cost_usd({"prompt_tokens": 1000, "completion_tokens": 500,
                                 "prompt_tokens_details": {"cached_tokens": 200}},
                                "deepseek-flash", cfg)
        # uncached 800*1 + cached 200*0.1 + output 500*2 = 1820 / 1e6
        self.assertAlmostEqual(cost["usd"], 0.00182, places=8)
        self.assertTrue(cost["priced"])
        unpriced = compute_cost_usd({"prompt_tokens": 10}, "unknown-model", cfg)
        self.assertFalse(unpriced["priced"])
        ledger = CostLedger(self.home)
        ledger.add("s1", {"prompt_tokens": 10_000, "completion_tokens": 1000},
                   "deepseek-flash", cfg, agent="alice")
        status = ledger.budget_status("s1", cfg, "alice")
        self.assertEqual(status["action"], "block")  # 0.012 > 0.01 session budget
        self.assertEqual(status["exceeded_scope"], "session")
        self.assertEqual(ledger.daily_total(), status["spend"]["daily"])
        agent_cfg = {"model_pricing": {"deepseek-*": {"input": 1.0, "output": 2.0}},
                     "agent_budgets": {"alice": 0.005}}
        agent_status = ledger.budget_status("s1", agent_cfg, "alice")
        self.assertEqual(agent_status["action"], "block")
        self.assertEqual(agent_status["exceeded_scope"], "agent")
        from fish_harness.config import DEFAULTS
        self.assertGreater(DEFAULTS["artifact_retention_seconds"], 0)
        self.assertGreater(DEFAULTS["artifact_max_total_bytes"], 0)
        self.assertIn("session_log_warn_bytes", DEFAULTS)
        self.assertIn("session_budget_usd", DEFAULTS)

    def test_loop_budget_blocks_second_turn(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider
        from fish_harness.types import UserInput

        provider = MockProvider([
            {"text": "one", "usage": {"prompt_tokens": 100_000, "completion_tokens": 1000}},
            {"text": "two"},
        ])
        cfg = {"provider": "mock", "model": "mock",
               "model_pricing": {"mock": {"input": 1.0, "output": 2.0}},
               "session_budget_usd": 0.05, "stream_responses": False}
        agent = FishAgent.create(cwd=str(self.project), home=self.home, config=cfg,
                                 provider=provider)
        try:
            agent.thread.submit(UserInput("first"))
            self.assertTrue(agent.thread.wait_idle(timeout=10))
            agent.thread.drain_events()
            agent.thread.submit(UserInput("second"))
            self.assertTrue(agent.thread.wait_idle(timeout=10))
            events = agent.thread.drain_events()
            self.assertEqual(len(provider.calls), 1, "provider should not run after budget block")
            self.assertTrue(any(e.type == "budget_exceeded" for e in events))
            self.assertTrue(any(e.type == "turn_aborted" and e.data.get("reason") == "budget"
                                for e in events))
            from fish_harness.costs import CostLedger
            row = CostLedger(self.home).get(agent.thread.session_id)
            self.assertGreater(row["usd"], 0.05)
            self.assertEqual(row["calls"], 1)
        finally:
            agent.close()


class PromptRegistryTests(_TmpCase):
    def test_registry_versions_and_summary_prompt(self):
        from fish_harness.prompts import (prompt_text, prompt_versions, summary_system_prompt)

        versions = prompt_versions()
        for name in ("identity", "guidelines", "summary_system", "subagent_result_contract"):
            self.assertIn(name, versions)
            self.assertTrue(versions[name])
        prompt = summary_system_prompt("focus")
        for heading in ("## Goal", "## Constraints & Preferences", "## Verbatim User Requests"):
            self.assertIn(heading, prompt)
        self.assertIn("Additional instructions: focus", prompt)
        self.assertIn("fenced json block", prompt_text("subagent_result_contract"))

    def test_prompt_snapshot_written_and_audited(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import EchoProvider
        from fish_harness.types import UserInput

        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 provider=EchoProvider(),
                                 config={"provider": "echo", "model": "echo"})
        try:
            agent.thread.submit(UserInput("snapshot check"))
            self.assertTrue(agent.thread.wait_idle(timeout=10))
            events = agent.thread.drain_events()
            built = [e for e in events if e.type == "prompt_built"]
            self.assertTrue(built)
            data = built[0].data
            self.assertIn("identity", data.get("template_versions", {}))
            self.assertTrue(data.get("rendered_sha256"))
            snap = pathlib.Path(data["snapshot"])
            self.assertTrue(snap.is_file())
            payload = json.loads(snap.read_text(encoding="utf-8"))
            self.assertEqual(payload["rendered_sha256"], data["rendered_sha256"])
            self.assertIn("fish_harness", payload["rendered_text"])
            self.assertIn("identity", [s["name"] for s in payload["sections"]])
            if os.name != "nt":
                self.assertEqual(snap.stat().st_mode & 0o777, 0o600)
        finally:
            agent.close()


class PlannerAndCronTests(_TmpCase):
    def test_plan_dependencies_and_tool_rendering(self):
        from fish_harness.planner import PlanStore

        store = PlanStore(self.home)
        store.set_goal("s1", "ship feature")
        store.add("s1", "design", owner="alice", acceptance="design reviewed")
        store.add("s1", "implement", depends_on=["t1"])
        with self.assertRaises(ValueError):
            store.update("s1", "t2", status="in_progress")
        self.assertEqual(store.next_ready("s1")["id"], "t1")
        store.update("s1", "t1", status="in_progress")
        store.complete("s1", "t1", verification="reviewed")
        self.assertEqual(store.next_ready("s1")["id"], "t2")
        with self.assertRaises(ValueError):
            store.update("s1", "t1", depends_on=["t2"])
        text = store.read("s1")
        self.assertIn("x] t1", text)
        self.assertIn("Next ready task: t2", text)
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            session = runtime.sessions.create(cwd=str(self.project), model="mock")
            thread = runtime.create_thread(session=session)
            tool = runtime.registry.get("plan")
            self.assertIsNotNone(tool)
            sid = runtime.session_id
            out = json.loads(tool.handler(runtime.tool_ctx, {
                "action": "add", "title": "live plan task", "acceptance": "tests pass"}))
            self.assertEqual(out["tasks"][0]["status"], "pending")
            rendered = thread.engine.prompt_builder.render(thread.engine.variables)
            self.assertIn("Structured plan", rendered)
            self.assertIn("live plan task", rendered)
        finally:
            runtime.mcp.close_all()

    def test_cron_retry_backoff_dead_letter_and_alert(self):
        from fish_harness.scheduler import Scheduler, parse_schedule

        received: list[dict] = []

        class Alert(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                received.append(json.loads(self.rfile.read(length) or b"{}"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

        server = ThreadingHTTPServer(("127.0.0.1", 0), Alert)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_address[1]}/alert"
        try:
            sched = Scheduler(self.home, config={},
                              runner=lambda job: ("error", "out", 1, "boom"))
            base = "2026-01-01T00:00:00Z"
            job = sched.store.create(name="flaky",
                                     schedule=parse_schedule("every 10m", now=base),
                                     now=base, max_retries=2,
                                     retry_backoff_seconds=30, notify_url=url)
            self.assertEqual(job["max_retries"], 2)
            import datetime as _dt
            t0 = _dt.datetime(2026, 1, 1, 0, 10, 0, tzinfo=_dt.timezone.utc)
            first = sched.tick(now=t0)
            self.assertEqual(first[0]["status"], "error")
            after = sched.store.get(job["id"])
            self.assertEqual(after["state"], "scheduled")
            self.assertEqual(after["retry_attempt"], 1)
            self.assertIsNotNone(after["next_retry_at"])
            self.assertEqual(sched.tick(now=t0 + _dt.timedelta(seconds=10)), [])
            second = sched.tick(now=t0 + _dt.timedelta(seconds=31))
            self.assertEqual(len(second), 1)
            # attempt 1 failed at +31s with 60s backoff -> due at +91s
            third = sched.tick(now=t0 + _dt.timedelta(seconds=92))
            self.assertEqual(len(third), 1)
            dead = sched.store.get(job["id"])
            self.assertEqual(dead["state"], "dead")
            self.assertFalse(dead["enabled"])
            self.assertIsNotNone(dead["dead_at"])
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0]["job_id"], job["id"])
            self.assertEqual(received[0]["attempts"], 3)
        finally:
            server.shutdown()
            server.server_close()

    def test_cron_success_resets_retry_attempt(self):
        from fish_harness.scheduler import Scheduler, parse_schedule

        state = {"n": 0}

        def runner(job):
            state["n"] += 1
            return ("error", "", 1, "boom") if state["n"] == 1 else ("ok", "done", 0, None)

        sched = Scheduler(self.home, config={}, runner=runner)
        base = "2026-01-01T00:00:00Z"
        job = sched.store.create(name="recover", schedule=parse_schedule("every 1s", now=base),
                                 now=base, max_retries=3, retry_backoff_seconds=5)
        import datetime as _dt
        t0 = _dt.datetime(2026, 1, 1, 0, 0, 1, tzinfo=_dt.timezone.utc)
        sched.tick(now=t0)
        self.assertEqual(sched.store.get(job["id"])["retry_attempt"], 1)
        sched.tick(now=t0 + _dt.timedelta(seconds=6))
        fresh = sched.store.get(job["id"])
        self.assertEqual(fresh["retry_attempt"], 0)
        self.assertEqual(fresh["last_status"], "ok")


class MemoryAndSearchTests(_TmpCase):
    def test_scoped_memory_ttl_and_provenance(self):
        from fish_harness.memory import MemoryStore

        store = MemoryStore(self.home, workspace="ws-alpha", agent="coder")
        store.apply("workspace", [{"action": "add", "content": "repo uses pytest",
                                   "source": "user", "ttl_days": 10}],
                    session_id="sess-1")
        store.apply("agent", [{"action": "add", "content": "temporary note",
                               "ttl_days": 0.0000001}])
        snapshot = store.snapshot()
        self.assertIn("Workspace Memory", snapshot)
        self.assertIn("repo uses pytest", snapshot)
        meta = store.metadata("workspace")
        self.assertEqual(meta[0]["source"], "user")
        self.assertEqual(meta[0]["session_id"], "sess-1")
        time.sleep(0.03)
        self.assertNotIn("temporary note", store.read("agent"))
        other = MemoryStore(self.home, workspace="ws-beta")
        self.assertNotIn("repo uses pytest", other.snapshot())

    def test_fts_search_matches_cjk_and_short_queries(self):
        from fish_harness.conversations import ConversationIndex
        from fish_harness.session import SessionStore

        index = ConversationIndex(self.home)
        row = index.create(source="cli", cwd=str(self.project), model="mock")
        log = SessionStore(self.home / "sessions").open(row["id"])
        log.append("user_message", text="我们需要中文检索测试上下文以及 SQLite 索引")
        log.append("assistant_message", text="updated ConversationIndex search implementation")
        index.sync()
        hits = index.search("中文检索测试")
        self.assertTrue(hits, "3+ char CJK FTS search should hit")
        self.assertEqual(hits[0]["session_id"], row["id"])
        short = index.search("检索")
        self.assertTrue(short, "2-char query should fall back to LIKE")
        english = index.search("ConversationIndex")
        self.assertTrue(english)


class ObservabilityTests(_TmpCase):
    def test_error_taxonomy(self):
        from fish_harness.errors import classify_error
        from fish_harness.provider_transport import ProviderHTTPError

        limited = classify_error(ProviderHTTPError(429, {}, "slow down", "http://x"))
        self.assertEqual(limited["code"], "rate_limited")
        self.assertTrue(limited["retryable"])
        auth = classify_error(ProviderHTTPError(401, {}, "bad key", "http://x"))
        self.assertEqual(auth["code"], "auth_error")
        cancel = classify_error(RuntimeError("request cancelled"))
        self.assertEqual(cancel["code"], "cancelled")
        overflow = classify_error(RuntimeError("maximum context length exceeded"))
        self.assertEqual(overflow["code"], "context_overflow")

    def test_metrics_endpoint_aggregates_sessions_and_costs(self):
        from fish_harness import webui
        from fish_harness.costs import CostLedger
        from fish_harness.session import SessionStore

        log = SessionStore(self.home / "sessions").create(cwd=str(self.project), model="mock")
        log.append("turn_started", trace_id="t" * 32)
        log.append("tool_result", name="read_file", content="ok", is_error=False)
        log.append("cost_update", input_tokens=100, output_tokens=20, usd=0.001)
        log.append("turn_completed", stop_reason="completed")
        CostLedger(self.home).add("sess-metrics", {"prompt_tokens": 100, "completion_tokens": 20},
                                  "deepseek-flash",
                                  {"model_pricing": {"deepseek-*": {"input": 1.0, "output": 2.0}}})
        console = webui.ConsoleServer(self.home, self.project,
                                      config={"provider": "echo", "model": "echo"},
                                      require_auth=False)
        port = console.start("127.0.0.1", 0)
        try:
            code, _, raw = _http(f"http://127.0.0.1:{port}/api/v1/metrics")
            self.assertEqual(code, 200, raw)
            payload = json.loads(raw)
            self.assertGreaterEqual(payload["counters"]["sessions"], 1)
            self.assertGreaterEqual(payload["counters"]["turns_completed"], 1)
            self.assertEqual(payload["tokens"]["input_tokens"], 100)
            self.assertGreater(payload["cost"]["total_usd"], 0)
            self.assertGreaterEqual(payload["latency_seconds"]["turns"], 1)
        finally:
            console.stop()

    def test_rotate_jsonl(self):
        from fish_harness.platform_utils import rotate_jsonl

        path = self.home / "x.jsonl"
        path.write_text("a\n" * 100, encoding="utf-8")
        self.assertTrue(rotate_jsonl(path, 100, backup_count=2))
        self.assertFalse(path.exists())
        self.assertTrue((self.home / "x.jsonl.1").is_file())
        path.write_text("b\n" * 100, encoding="utf-8")
        self.assertTrue(rotate_jsonl(path, 100, backup_count=2))
        self.assertTrue((self.home / "x.jsonl.2").is_file())


class MultiAgentClosureTests(_TmpCase):
    def test_durable_job_outbox_delivered_on_parent_thread(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            parent = runtime.sessions.create(cwd=str(self.project), model="mock")
            parent_thread = runtime.create_thread(session=parent)
            reply = ('Done.\n```json\n{"summary":"background done","files":["a.py"],'
                     '"verification":["tests ok"]}\n```')
            runtime.provider_factory = lambda: MockProvider([{"text": reply}])
            manager = SubagentManager(runtime)
            result = manager.run_sync({"goal": "bg task", "timeout": 10},
                                      parent_session_id=parent.session_id,
                                      background=True)
            self.assertEqual(result.status, "completed")
            self.assertEqual(result.parent_trace_id, parent_thread.trace_id)
            self.assertEqual(len(result.trace_id), 32)
            jobs = manager.list_jobs(parent.session_id)
            self.assertTrue(jobs)
            self.assertEqual(jobs[0]["delivery"], "background")
            self.assertFalse(jobs[0]["delivered"])
            self.assertEqual(manager.deliver_pending_results(parent_thread, parent.session_id), 1)
            events = parent_thread.drain_events()
            self.assertTrue(any(e.type == "subagent_result" for e in events),
                            [e.type for e in events])
            self.assertTrue(manager.list_jobs(parent.session_id)[0]["delivered"])
        finally:
            runtime.mcp.close_all()

    def test_stale_running_job_recovered_to_interrupted(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            jobs_dir = self.home / "subagents" / "jobs"
            jobs_dir.mkdir(parents=True, exist_ok=True)
            (jobs_dir / "stale1.json").write_text(json.dumps({
                "id": "stale1", "goal": "old", "role": "worker", "depth": 1,
                "parent_session_id": "p1", "session_id": "stale1", "status": "running",
                "pid": 999999, "created_at": time.time(), "delivery": "background",
                "delivered": False, "result": None,
            }), encoding="utf-8")
            manager = SubagentManager(runtime)
            rows = manager.list_jobs("p1")
            self.assertEqual(rows[0]["status"], "interrupted")
            self.assertIn("exited", rows[0]["error"])
        finally:
            runtime.mcp.close_all()

    def test_worktree_isolation_returns_branch(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        repo = self.base / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        (repo / "README.md").write_text("hello\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
        runtime = FishRuntime(repo, load_config(repo, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            native = runtime.sessions.create(cwd=str(repo), model="mock")
            runtime.session_id = native.session_id
            reply = ('Wrote.\n```json\n{"summary":"isolated work","files":["README.md"],'
                     '"verification":["git diff"]}\n```')
            runtime.provider_factory = lambda: MockProvider([{"text": reply}])
            result = SubagentManager(runtime).run_sync(
                {"goal": "edit in worktree", "isolation": "worktree", "timeout": 15},
                parent_session_id=native.session_id)
            self.assertEqual(result.status, "completed", result.summary)
            self.assertTrue(result.worktree and pathlib.Path(result.worktree).is_dir())
            self.assertTrue(result.branch.startswith("fish-subagent/"))
            branches = subprocess.run(["git", "branch", "--list", result.branch], cwd=repo,
                                      capture_output=True, text=True, check=True).stdout
            self.assertIn(result.branch, branches)
        finally:
            runtime.mcp.close_all()

    def test_reviewer_contract_retry_and_failure(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            ok_reply = ('Review done.\n```json\n{"summary":"looks good",'
                        '"decisions":["approve"],"verification":["ran tests"]}\n```')
            runtime.provider_factory = lambda: MockProvider([
                {"text": "Looks fine without json."}, {"text": ok_reply}])
            result = SubagentManager(runtime).run_sync({"goal": "review patch",
                                                        "role": "reviewer", "timeout": 15})
            self.assertEqual(result.status, "completed", result.summary)
            self.assertTrue(result.structured_valid)
            self.assertIn("ran tests", result.verification)
            runtime.provider_factory = lambda: MockProvider([
                {"text": "plain one"}, {"text": "plain two"}])
            failed = SubagentManager(runtime).run_sync({"goal": "review again",
                                                         "role": "reviewer", "timeout": 15})
            self.assertEqual(failed.status, "contract_failed")
            self.assertFalse(failed.structured_valid)
        finally:
            runtime.mcp.close_all()

    def test_collab_bus_tool_and_inbox(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        try:
            runtime.agent_name = "planner"
            session = runtime.sessions.create(cwd=str(self.project), model="mock")
            runtime.create_thread(session=session)
            tool = runtime.registry.get("agent_bus")
            self.assertIsNotNone(tool)
            out = json.loads(tool.handler(runtime.tool_ctx, {
                "action": "post", "board": "plan", "text": "step 1 ready"}))
            self.assertEqual(out["posted"]["author"], "planner")
            sent = json.loads(tool.handler(runtime.tool_ctx, {
                "action": "send", "to": "worker-a", "text": "please verify"}))
            self.assertEqual(sent["sent"]["from"], "planner")
            from fish_harness.collab import CollabStore
            inbox = CollabStore(self.home).inbox("worker-a")
            self.assertEqual(inbox[0]["text"], "please verify")
            self.assertEqual(CollabStore(self.home).inbox("worker-a"), [])
        finally:
            runtime.mcp.close_all()


class SecurityIntegrationTests(_TmpCase):
    def test_rbac_audit_and_user_management_over_http(self):
        from fish_harness import webui
        from fish_harness.auth import UserStore

        store = UserStore(self.home)
        _, alice_token = store.create("alice", "operator")
        _, vera_token = store.create("vera", "viewer")
        console = webui.ConsoleServer(self.home, self.project,
                                      config={"provider": "echo", "model": "echo"},
                                      token="master-token", require_auth=True)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            code, _, raw = _http(base + "/login", "POST", {"token": alice_token})
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)["role"], "operator")
            # header auth works too
            op_headers = {"X-Fish-Token": alice_token}
            viewer_headers = {"X-Fish-Token": vera_token}
            master_headers = {"X-Fish-Token": "master-token"}
            code, _, raw = _http(base + "/api/v1/me", headers=op_headers)
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)["user"], "alice")
            code, _, _ = _http(base + "/api/v1/overview", headers=viewer_headers)
            self.assertEqual(code, 200)
            code, _, _ = _http(base + "/api/v1/sessions", "POST",
                               {"title": "denied"}, headers=viewer_headers)
            self.assertEqual(code, 403)
            code, _, _ = _http(base + "/api/v1/users", "POST",
                               {"name": "bob", "role": "viewer"}, headers=op_headers)
            self.assertEqual(code, 403)
            code, _, raw = _http(base + "/api/v1/users", "POST",
                                 {"name": "bob", "role": "viewer"}, headers=master_headers)
            self.assertEqual(code, 201, raw)
            bob = json.loads(raw)
            self.assertEqual(bob["user"]["name"], "bob")
            self.assertTrue(bob["token"])
            # cron writes can run arbitrary scripts, so they are admin-only now.
            code, _, raw = _http(base + "/api/v1/cron", "POST", {}, headers=op_headers)
            self.assertEqual(code, 403, raw)
            # percent-encoded route heads must not bypass RBAC either.
            code, _, raw = _http(base + "/api/v1/%75sers", "POST",
                                 {"name": "eve", "role": "viewer"}, headers=op_headers)
            self.assertEqual(code, 403, raw)
            code, _, raw = _http(base + "/api/v1/%61udit?limit=5", headers=viewer_headers)
            self.assertEqual(code, 403, raw)
            code, _, raw = _http(base + "/api/v1/audit?limit=50", headers=master_headers)
            self.assertEqual(code, 200, raw)
            entries = json.loads(raw)["entries"]
            self.assertTrue(any(e["user"] == "alice" and e["method"] == "POST" for e in entries))
            self.assertTrue(any(e.get("action") == "login" for e in entries))
            code, _, raw = _http(base + "/api/v1/users", headers=viewer_headers)
            self.assertEqual(code, 403)
        finally:
            console.stop()

    def test_connector_request_tool_is_ssrf_safe_and_uses_token(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.connections import ConnectionStore
        from fish_harness.providers import MockProvider

        seen = {}

        class Target(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                seen["path"] = self.path
                seen["auth"] = self.headers.get("Authorization")
                body = json.dumps({"items": [1, 2, 3]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Target)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            store = ConnectionStore(self.home)
            account = store.connect_app("gmail", alias="work", credentials={"token": "tok-secret"})
            cfg = load_config(self.project, home=self.home, env={})
            cfg.update({"connector_endpoints": {"work": {"base_url": f"http://127.0.0.1:{port}"}},
                        "connector_write_enabled": False})
            runtime = FishRuntime(self.project, cfg, self.home, provider=MockProvider([]))
            try:
                tool = runtime.registry.get("connector_request")
                self.assertIsNotNone(tool)
                out = json.loads(tool.handler(runtime.tool_ctx, {
                    "connection": account["id"], "path": "/messages", "query": {"q": "x"}}))
                self.assertTrue(out["ok"])
                self.assertEqual(out["body"]["items"], [1, 2, 3])
                self.assertEqual(seen["auth"], "Bearer tok-secret")
                self.assertEqual(seen["path"], "/messages?q=x")
                self.assertNotIn("tok-secret", json.dumps(out))
                with self.assertRaises(ValueError):
                    tool.handler(runtime.tool_ctx, {"connection": "work", "method": "POST",
                                                    "path": "/send", "body": {}})
                with self.assertRaises(ValueError):
                    tool.handler(runtime.tool_ctx, {"connection": "work",
                                                    "path": "http://evil.example/x"})
                with self.assertRaises(ValueError):
                    tool.handler(runtime.tool_ctx, {"connection": "work", "path": "/../secret"})
            finally:
                runtime.mcp.close_all()
        finally:
            server.shutdown()
            server.server_close()

    def test_platform_event_parsers_and_inbound_webhook(self):
        from fish_harness import webui
        from fish_harness.im import parse_platform_event

        feishu = parse_platform_event("feishu", {
            "schema": "2.0", "header": {"event_type": "im.message.receive_v1"},
            "event": {"sender": {"sender_id": {"open_id": "ou_1"}},
                      "message": {"chat_id": "oc_1", "message_id": "om_1", "chat_type": "p2p",
                                  "message_type": "text", "content": "{\"text\":\"hello feishu\"}"}}})
        self.assertEqual(feishu.platform, "feishu")
        self.assertEqual(feishu.text, "hello feishu")
        self.assertEqual(feishu.user_id, "ou_1")
        qq = parse_platform_event("qq", {
            "post_type": "message", "message_type": "group", "group_id": 123,
            "message_id": 55, "user_id": 9, "raw_message": "hello qq",
            "sender": {"user_id": 9}})
        self.assertEqual(qq.platform, "qq")
        self.assertEqual(qq.chat_id, "123")
        self.assertEqual(qq.text, "hello qq")
        self.assertEqual(parse_platform_event("feishu", {"type": "url_verification",
                                                         "challenge": "chal-1"}),
                         ("challenge", "chal-1"))
        console = webui.ConsoleServer(self.home, self.project, config={
            "provider": "echo", "model": "echo",
            "gateway": {"platforms": {"feishu": {"verification_token": "vt-1"}}}},
            require_auth=False)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            code, _, raw = _http(base + "/webhook/inbound/feishu", "POST",
                                 {"type": "url_verification", "challenge": "abc"},
                                 headers={"X-Webhook-Token": "vt-1"})
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)["challenge"], "abc")
            code, _, _ = _http(base + "/webhook/inbound/feishu", "POST",
                               {"type": "url_verification", "challenge": "abc"},
                               headers={"X-Webhook-Token": "wrong"})
            self.assertEqual(code, 401)
        finally:
            console.stop()

    def test_supply_chain_license_inventory_and_manifest(self):
        spec = importlib.util.spec_from_file_location(
            "sc_r79", ROOT / "scripts" / "supply_chain_check.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        inventory = module.license_inventory()
        self.assertTrue(inventory["passed"], inventory["denied_licenses"])
        manifest = module.tree_manifest(roots=("src/fish_harness",))
        self.assertGreater(manifest["file_count"], 20)
        signature = module.sign_manifest(manifest, "secret-key")
        self.assertEqual(signature, module.sign_manifest(manifest, "secret-key"))
        self.assertNotEqual(signature, module.sign_manifest(manifest, "other-key"))


if __name__ == "__main__":
    unittest.main()
