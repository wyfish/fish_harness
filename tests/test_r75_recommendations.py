"""r75: context v2 recommendation follow-ups.

Covers epoch-aware compaction locks, surface_op/depth lineage + rehydrate,
summary anchor index, ledger kinds/reground, cancellation, micro-compaction,
native compaction payload, usage buckets, meter calibration and recall eval.
"""
from __future__ import annotations

import http.server
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _msg(role, content, seq=None, tool_calls=None, tool_call_id=None, name=None):
    from fish_harness.types import Message, ToolCall
    calls = [ToolCall(c[0], c[1], c[2]) for c in (tool_calls or [])]
    return Message(role=role, content=content, tool_calls=calls, seq=seq,
                   tool_call_id=tool_call_id, name=name)


def _runtime(tmp, **extra):
    from fish_harness.agent import FishRuntime
    from fish_harness.providers import MockProvider
    base = pathlib.Path(tmp)
    cfg = {"context_engine": "staged", "provider": "mock", "model": "mock",
           "home": str(base / "home")}
    cfg.update(extra)
    return FishRuntime(cwd=str(base), config=cfg, home=str(base / "home"),
                       provider=MockProvider(extra.pop("mock_script", [{"text": "ok"}])))


class EpochAndSurfaceTests(unittest.TestCase):
    def test_end_seed_marks_previous_compaction_start_stale(self):
        from fish_harness.session import SessionStore
        from fish_harness.context_runtime import boot_id
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = SessionStore(pathlib.Path(tmp) / "sessions")
            log = store.create(cwd=tmp, model="mock")
            log.append("compaction/start", compaction_id="c1",
                       owner={"pid": os.getpid(), "boot_id": boot_id()})
            self.assertIsNotNone(log.active_compaction_start())
            log.append_end_seed(reason="restart")
            self.assertIsNone(log.active_compaction_start(),
                              "start before the newest end-seed is from a dead epoch")
            log.append("compaction/start", compaction_id="c2",
                       owner={"pid": os.getpid(), "boot_id": boot_id()})
            active = log.active_compaction_start()
            self.assertEqual(active.data["compaction_id"], "c2")

    def test_thread_stop_appends_end_seed(self):
        from fish_harness.types import Shutdown
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            rt = _runtime(tmp)
            th = rt.create_thread()
            th.start()
            th.stop(timeout=2)
            types = [e.type for e in th.log.events]
            self.assertIn("session/end-seed", types)

    def test_compaction_event_has_surface_op_and_depth_lineage(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            rt = _runtime(tmp, context_window=400, context_tail_ratio=0.1, min_tail_messages=1,
                          max_summary_chars=1600, max_compactions_per_turn=1,
                          mock_script=[{"text": "summary one"}, {"text": "summary two"}])
            th = rt.create_thread()
            th.log.append("user_message", text="必须保留 API 兼容 " + "seed " * 20)
            for i in range(6):
                th.log.append("user_message", text=f"turn {i} " + "context " * 60)
                th.log.append("assistant_message", text="ok " + "x " * 60)
            first = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(first.type, "compaction", first.data)
            self.assertEqual(first.data["surface_op"]["op"], "replace")
            self.assertEqual(first.data["surface_op"]["mode"], "compact")
            self.assertEqual(first.data["checkpoint_depth"], 1)
            self.assertEqual(first.data["parent_summary_sha256"], "")
            th.log.append("user_message", text="second round " + "more " * 40)
            th.log.append("assistant_message", text="ok " + "y " * 60)
            for i in range(4):
                th.log.append("user_message", text=f"more {i} " + "context " * 60)
            second = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(second.type, "compaction", second.data)
            self.assertEqual(second.data["checkpoint_depth"], 2)
            self.assertEqual(second.data["surface_op"]["mode"], "compact")
            self.assertEqual(len(second.data["parent_summary_sha256"]), 64)
            self.assertTrue(second.data.get("summary_version", 0) >= 2)

    def test_summary_depth_rehydrates_from_raw_events(self):
        calls = []

        class RecordingProvider:
            name = "rec"

            def complete(self, messages, tools, model=None, cancel_event=None):
                from fish_harness.providers import ProviderResponse
                calls.append(json.dumps(messages, ensure_ascii=False))
                return ProviderResponse(text=f"LOSSY-SUMMARY-{len(calls)}")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            from fish_harness.agent import FishRuntime
            rt = FishRuntime(cwd=str(base), config={
                "context_engine": "staged", "provider": "mock", "model": "mock",
                "home": str(base / "home"), "context_window": 400,
                "context_tail_ratio": 0.1, "min_tail_messages": 1,
                "max_summary_chars": 800, "max_summary_depth": 1,
                "typed_summary_input": False, "summary_anchor_index": False},
                home=str(base / "home"), provider=RecordingProvider())
            th = rt.create_thread()
            th.log.append("user_message", text="RAW_UNIQUE_FACT_XYZ " + "seed " * 20)
            for i in range(5):
                th.log.append("user_message", text=f"turn {i} " + "context " * 60)
                th.log.append("assistant_message", text="ok " + "x " * 60)
            first = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(first.type, "compaction", first.data)
            self.assertFalse(first.data.get("rehydrated"))
            th.log.append("user_message", text="round two " + "more " * 60)
            th.log.append("assistant_message", text="ok " + "y " * 60)
            for i in range(4):
                th.log.append("user_message", text=f"more {i} " + "context " * 60)
            second = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(second.type, "compaction", second.data)
            self.assertTrue(second.data.get("rehydrated"),
                            "depth > max_summary_depth must rehydrate from raw log")
            self.assertEqual(second.data["surface_op"]["mode"], "rehydrate")
            self.assertIn("RAW_UNIQUE_FACT_XYZ", calls[-1],
                          "rehydrated summarization input must include raw original events")


class CancelAndProgressTests(unittest.TestCase):
    def test_cancel_event_aborts_compaction_and_closes_transaction(self):
        started = threading.Event()

        class SlowProvider:
            name = "slow"

            def complete(self, messages, tools, model=None, cancel_event=None):
                started.set()
                time.sleep(2.0)
                from fish_harness.providers import ProviderResponse
                return ProviderResponse(text="late summary")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            from fish_harness.agent import FishRuntime
            rt = FishRuntime(cwd=str(base), config={
                "context_engine": "staged", "provider": "mock", "model": "mock",
                "home": str(base / "home"), "context_window": 400,
                "context_tail_ratio": 0.1, "min_tail_messages": 1,
                "max_summary_chars": 800, "typed_summary_input": True},
                home=str(base / "home"), provider=SlowProvider())
            th = rt.create_thread()
            for i in range(8):
                th.log.append("user_message", text=f"turn {i} " + "context " * 80)
            cancel = threading.Event()
            result = {}

            def run():
                t0 = time.monotonic()
                result["event"] = th.engine.do_compact(th, auto_reason="manual",
                                                       cancel_event=cancel)
                result["elapsed"] = time.monotonic() - t0

            worker = threading.Thread(target=run)
            worker.start()
            self.assertTrue(started.wait(2.0))
            cancel.set()
            worker.join(2.0)
            self.assertFalse(worker.is_alive())
            self.assertLess(result["elapsed"], 1.5)
            event = result["event"]
            self.assertEqual(event.type, "compaction_blocked")
            self.assertEqual(event.data.get("reason"), "cancelled")
            self.assertIsNone(th.log.active_compaction_start())
            self.assertFalse([e for e in th.log.events if e.type == "compaction"])

    def test_micro_compaction_is_opt_in_and_prunes_tools(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            rt = _runtime(tmp, context_window=300, context_tail_ratio=0.4,
                          micro_compaction_enabled=True, micro_compaction_threshold=0.05)
            th = rt.create_thread()
            th.log.append("user_message", text="task")
            th.log.append("assistant_message", text="", tool_calls=[
                {"id": "c1", "name": "shell", "arguments": {}}])
            th.log.append("tool_result", content="X" * 2000, tool_call_id="c1", name="shell")
            th.log.append("assistant_message", text="", tool_calls=[
                {"id": "c2", "name": "shell", "arguments": {}}])
            th.log.append("tool_result", content="Y" * 2000, tool_call_id="c2", name="shell")
            th.log.append("user_message", text="latest")
            enabled = th.engine._maybe_micro_compact(th)
            self.assertTrue(enabled)
            events = [e.type for e in th.log.events]
            self.assertIn("micro_compaction", events)
            self.assertIn("tool_prune", events)
            # Disabled by default: no event when config is off.
            rt2 = _runtime(pathlib.Path(tmp) / "b", context_window=300,
                           context_tail_ratio=0.4)
            th2 = rt2.create_thread()
            th2.log.append("user_message", text="x" * 2000)
            self.assertFalse(th2.engine._maybe_micro_compact(th2))


class AnchorLedgerTests(unittest.TestCase):
    def test_ledger_kinds_and_anchor_extraction(self):
        from fish_harness.context_ledger import (ContextFactLedger, ensure_anchors,
                                                 extract_anchors, extract_facts)
        messages = [_msg("user", "必须保留 API 兼容；验收标准 acceptance criteria: pass；"
                                 "决定采用 SQLite；待办 follow up: 补测试；"
                                 "delegation sa-0-abc123 commit 872c1fe3 key OPENAI_API_KEY "
                                 "`context_window` issue #42 error TimeoutError", seq=1)]
        kinds = {fact.kind for fact in extract_facts(messages)}
        self.assertTrue({"user_constraint", "acceptance", "decision", "open_task"} <= kinds)
        anchors = extract_anchors(messages)
        for expected in ("sa-0-abc123", "872c1fe3", "OPENAI_API_KEY", "context_window",
                         "#42", "TimeoutError"):
            self.assertIn(expected, anchors)
        text = ensure_anchors("summary", anchors, max_extra_chars=200)
        self.assertIn("Anchors (auto-indexed):", text)
        self.assertLessEqual(len(text), 220)
        # Anchors carry forward across summaries.
        carry = extract_anchors([_msg("user", text)])
        self.assertIn("context_window", carry)
        ledger = ContextFactLedger()
        ledger.ingest(messages)
        self.assertEqual(ledger.verify_summary(""), ledger.pinned())

    def test_reground_prunes_ungrounded_facts(self):
        from fish_harness.context_ledger import ContextFact, ContextFactLedger
        from fish_harness.types import Event
        ledger = ContextFactLedger()
        ledger.add(ContextFact(kind="user_constraint", key="k", text="keep alpha",
                               pinned=True, provenance=[1]))
        ledger.add(ContextFact(kind="decision", key="d", text="ghost fact",
                               provenance=[99]))
        events = [Event(seq=1, ts="t", type="user_message", data={"text": "keep alpha"})]
        report = ledger.reground(events)
        self.assertEqual(report["verified"], 1)
        self.assertEqual(report["invalid"], 1)
        self.assertEqual(report["pruned"], 1)
        self.assertTrue(report["drift"])
        self.assertEqual(len(ledger.all()), 1)

    def test_compaction_emits_reground_and_anchor_stats(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            rt = _runtime(tmp, context_window=400, context_tail_ratio=0.1, min_tail_messages=1,
                          max_summary_chars=900, typed_summary_input=True,
                          ledger_reground_every=1)
            th = rt.create_thread()
            th.log.append("user_message",
                          text="必须保留 API 兼容 delegation sa-0-deadbeef commit 872c1fe3 "
                               + "seed " * 20)
            for i in range(7):
                th.log.append("user_message", text=f"turn {i} " + "context " * 60)
                th.log.append("assistant_message", text="ok " + "x " * 60)
            event = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(event.type, "compaction", event.data)
            self.assertGreater(event.data.get("anchor_total", 0), 0)
            self.assertIn("sa-0-deadbeef", event.data["summary"])
            reports = [e for e in th.log.events if e.type == "context_drift_report"]
            self.assertEqual(len(reports), 1, [e.type for e in th.log.events])
            self.assertIn("verified", reports[0].data)


class ProviderAndMeterTests(unittest.TestCase):
    def test_usage_buckets_disjoint_and_roundtrip(self):
        from fish_harness.context_accounting import ContextUsageTracker, extract_usage
        norm = extract_usage({
            "prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
            "prompt_tokens_details": {"cached_tokens": 400},
            "completion_tokens_details": {"reasoning_tokens": 25},
        })
        self.assertEqual(norm["uncached_input_tokens"], 600)
        self.assertEqual(norm["cache_read_tokens"], 400)
        self.assertEqual(norm["output_tokens"], 100)
        self.assertEqual(norm["reasoning_tokens"], 25)
        self.assertEqual(norm["buckets_total_tokens"], 600 + 400 + 100)
        tracker = ContextUsageTracker(model="m")
        self.assertTrue(tracker.update_from_response({
            "input_tokens": 300, "output_tokens": 50,
            "cache_read_input_tokens": 200, "cache_creation_input_tokens": 80,
        }, estimated_prompt_tokens=100))
        self.assertEqual(tracker.uncached_input_tokens, 100)
        self.assertEqual(tracker.cache_write_tokens, 80)
        clone = ContextUsageTracker.from_snapshot(tracker.snapshot())
        self.assertEqual(clone.buckets_total_tokens, tracker.buckets_total_tokens)
        tracker.reset_after_compaction(10)
        self.assertEqual(tracker.buckets_total_tokens, 0)

    def test_meter_calibration_scales_and_clamps(self):
        from fish_harness.context_meter import ContextMeter
        history = [{"role": "user", "content": "x" * 400}]
        base = ContextMeter({"context_window": 10000}).measure(history, prompt_text="sys")
        calibrated = ContextMeter({"context_window": 10000,
                                   "meter_calibrations": {"m": 1.25}}).measure(
            history, prompt_text="sys", model="m")
        self.assertEqual(calibrated["source"], "calibrated")
        self.assertEqual(calibrated["breakdown"]["calibration"], 1.25)
        self.assertGreater(calibrated["current_tokens"], base["current_tokens"])
        clamped = ContextMeter({"context_window": 10000,
                                "meter_calibrations": {"m": 9.0}}).calibration_factor("m")
        self.assertEqual(clamped, 1.33)

    def test_native_compaction_payload(self):
        from fish_harness.providers import OpenAICompatProvider
        captured = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps({"choices": [{"message": {"content": "ok"},
                                                   "finish_reason": "stop"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            provider = OpenAICompatProvider(f"http://127.0.0.1:{port}/v1", "k", "m",
                                            native_compaction=True,
                                            native_compaction_threshold=12345,
                                            api_mode="chat_completions")
            response = provider.complete([{"role": "user", "content": "hi"}], [])
            self.assertEqual(response.text, "ok")
            self.assertEqual(captured["body"]["context_management"],
                             [{"type": "compaction", "compact_threshold": 12345}])
            plain = OpenAICompatProvider(f"http://127.0.0.1:{port}/v1", "k", "m")
            plain.complete([{"role": "user", "content": "hi"}], [])
            self.assertNotIn("context_management", captured["body"])
        finally:
            server.shutdown()
            server.server_close()

    def test_provider_router_cancel_passes_through(self):
        from fish_harness.context_resilience import SummaryRouter
        calls = []

        class CancelAware:
            name = "aware"

            def complete(self, messages, tools, model=None, cancel_event=None):
                calls.append(cancel_event)
                from fish_harness.providers import ProviderResponse
                return ProviderResponse(text="SUMMARY")

        cancel = threading.Event()
        router = SummaryRouter([CancelAware()], timeout_seconds=0.5)
        result = router.complete(lambda chars: [{"role": "user", "content": "x"}],
                                 cancel_event=cancel)
        self.assertEqual(result.text, "SUMMARY")
        self.assertIs(calls[0], cancel)


class RecallEvalTests(unittest.TestCase):
    def test_recall_eval_detects_closed_book_loss_and_recovery(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("context_eval", ROOT / "scripts/context_eval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        result = mod.run_recall_eval(rounds=3)
        self.assertTrue(result["passed"], result)
        self.assertLess(result["closed_book_recall"], result["ledger_anchor_recall"])
        self.assertGreaterEqual(result["ledger_anchor_recall"], 0.8)
        self.assertGreaterEqual(result["recovery_recall"], result["ledger_anchor_recall"])


if __name__ == "__main__":
    unittest.main()
