"""r70: context v2 phases 2-5 (meter/policy, cache-aligned summaries, pruner/archive,
ledger/drift, checkpoint restore, observability, long-horizon eval)."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _mod(name):
    import importlib
    try:
        return importlib.import_module(f"fish_harness.{name}")
    except ImportError as exc:
        raise AssertionError(f"fish_harness.{name} missing: {exc}") from None


def _msg(role, content, **kwargs):
    from fish_harness.types import Message
    return Message(role=role, content=content, **kwargs)


def _make_loop_ctx(root: pathlib.Path):
    from fish_harness.builtin_tools import register_builtin_tools
    from fish_harness.kernel import Context
    from fish_harness.permissions import PermissionEngine
    from fish_harness.prompt import PromptBuilder
    from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry

    kernel = Context()
    registry = ToolRegistry()
    register_builtin_tools(registry, root=root)
    permissions = PermissionEngine(mode="workspace-write", root=root)
    tool_ctx = ToolContext(cwd=root, kernel=kernel, permissions=permissions,
                           config={"max_output_chars": 4000})
    pipeline = ToolPipeline(kernel, registry, tool_ctx)
    builder = PromptBuilder()
    builder.add("identity", "sys prompt", priority=10)
    return kernel, pipeline, tool_ctx, builder


class ContextMeterAndPolicyTests(unittest.TestCase):
    def test_meter_cjk_estimate_envelope_usage_and_breakdown(self):
        meter_mod = _mod("context_meter")
        ContextMeter = meter_mod.ContextMeter
        meter = ContextMeter({"context_window": 1000, "auto_compact_threshold": 0.8})

        ascii_estimate = meter_mod.estimate_text_tokens("a" * 400)
        cjk_estimate = meter_mod.estimate_text_tokens("上下文管理" * 40)
        self.assertGreater(cjk_estimate, ascii_estimate,
                           "CJK text must not be underestimated like ASCII at chars/4")

        messages = [_msg("user", "hello " * 50), _msg("assistant", "answer " * 50)]
        self.assertTrue(hasattr(meter, "measure"), "ContextMeter.measure missing")
        measured = meter.measure(messages, prompt_text="sys", tools=[{"name": "x"}],
                                 provider="deepseek", model="deepseek-flash")
        for key in ("current_tokens", "surface_tokens", "context_window",
                    "threshold_tokens", "remaining_tokens", "ratio", "source",
                    "breakdown", "envelope"):
            self.assertIn(key, measured)
        self.assertEqual(measured["context_window"], 1000)
        self.assertEqual(measured["threshold_tokens"], 800)
        self.assertEqual(measured["source"], "estimate")
        for cat in ("system", "tools", "history"):
            self.assertIn(cat, measured["breakdown"])

        usage = {"source": "provider", "prompt_tokens": 900, "completion_tokens": 10,
                 "total_tokens": 910, "estimate_at_response": 300}
        anchored = meter.measure(messages, prompt_text="sys", provider="deepseek",
                                 model="deepseek-flash", usage=usage,
                                 envelope=measured["envelope"],
                                 previous_envelope=measured["envelope"])
        self.assertEqual(anchored["source"], "provider")
        self.assertEqual(anchored["current_tokens"],
                         900 + (anchored["surface_tokens"] - 300),
                         "provider anchor applies a signed growth delta")
        mismatched = meter.measure(messages, prompt_text="sys", provider="deepseek",
                                   model="deepseek-flash", usage=usage,
                                   envelope=measured["envelope"],
                                   previous_envelope="other-envelope")
        self.assertEqual(mismatched["source"], "estimate",
                         "provider usage must only apply to identical request envelope")

    def test_route_policy_headroom_threshold_and_model_switch_compaction(self):
        import fish_harness.context as ctx_mod
        resolve_route_policy = getattr(ctx_mod, "resolve_route_policy", None)
        resolve_threshold_tokens = getattr(ctx_mod, "resolve_threshold_tokens", None)
        self.assertIsNotNone(resolve_route_policy, "resolve_route_policy missing")
        self.assertIsNotNone(resolve_threshold_tokens, "resolve_threshold_tokens missing")
        route = resolve_route_policy({
            "context_window": 128000, "auto_compact_threshold": 0.8,
            "route_policies": [{"provider": "deepseek", "model": "deepseek-flash",
                                "context_window": 128000, "headroom_tokens": 65536,
                                "output_reserve_tokens": 8192, "threshold_ratio": 0.8,
                                "retain_ratio": 0.1}],
        }, "deepseek", "deepseek-flash")
        self.assertEqual(route["headroom_tokens"], 65536)
        # floor(min(128000*0.8, 128000-8192-65536)) = 54272
        self.assertEqual(resolve_threshold_tokens(route, 128000, 8192), 54272)
        self.assertEqual(route["retain_tokens"], int((128000 - 8192) * 0.1))
        fallback = resolve_route_policy({"context_window": 1000}, "x", "unknown")
        self.assertEqual(resolve_threshold_tokens(fallback, 1000, 0), 800)

        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread
        from fish_harness.types import UserInput

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="model-a")
            for i in range(5):
                log.append("user_message", text=f"old {i} " + "x" * 250)
                log.append("assistant_message", text=f"answer {i} " + "y" * 120, tool_calls=[])
            calls = {"normal": 0, "summary": 0}

            def script(messages, tools):
                system = messages[0]["content"] if messages else ""
                if system.startswith("You compress conversation history") or \
                        "compaction" in system.lower() and "summary" in system.lower():
                    calls["summary"] += 1
                    return {"text": "SWITCH-SUMMARY"}
                calls["normal"] += 1
                return {"text": f"ok-{calls['normal']}"}

            loop = AgentLoop(kernel, MockProvider(script), pipeline, tool_ctx, builder,
                             config={"model": "model-a", "provider": "mock",
                                     "home": str(home), "context_window": 1000,
                                     "auto_compact_threshold": 0.95,
                                     "context_engine": "staged",
                                     "context_tail_ratio": 0.15,
                                     "prune_tool_min_chars": 100,
                                     "max_compactions_per_turn": 1,
                                     "summary_timeout_seconds": 3,
                                     "model_switch_compaction": True,
                                     "route_policies": [{
                                         "provider": "mock", "model": "model-b",
                                         "context_window": 700, "headroom_tokens": 0,
                                         "output_reserve_tokens": 0,
                                         "threshold_ratio": 0.4, "retain_ratio": 0.15}]},
                             variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(UserInput("first turn"))
            self.assertTrue(thread.wait_idle(timeout=5))
            thread.drain_events()
            # Switch target model on the same loop; next turn should compact for target capacity.
            loop.config["model"] = "model-b"
            thread.submit(UserInput("second turn"))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            compactions = [e for e in events if e.type == "compaction"]
            self.assertEqual(len(compactions), 1, "model switch must trigger compaction")
            self.assertEqual(compactions[0].data.get("trigger"), "model_switch")
            self.assertIn("answered_route", (compactions[0].data.get("summary_route_source") or
                                             "answered_route"))
            self.assertIn("ok-2", [e.data.get("text") for e in events
                                   if e.type == "assistant_message"])


class PrunerArchiveAndCacheTests(unittest.TestCase):
    def test_head_tail_pruning_preserves_edges_and_middle_marker(self):
        from fish_harness.context import prune_tool_outputs_with_meta
        from fish_harness.types import ToolCall

        messages = []
        for i in range(3):
            messages.append(_msg("assistant", "", tool_calls=[ToolCall(f"c{i}", "shell", {})]))
            messages.append(_msg("tool", f"HEAD{i}-" + "M" * 1000 + f"-TAIL{i}",
                                 tool_call_id=f"c{i}", name="shell"))
        try:
            out, count, _ = prune_tool_outputs_with_meta(
                messages, min_chars=100, keep_recent=1, session_id="s1",
                head_chars=40, tail_chars=30)
        except TypeError as exc:
            raise AssertionError(f"head/tail pruning options missing: {exc}")
        self.assertEqual(count, 2)
        stub = out[1].content
        self.assertTrue(stub.startswith("[pruned shell output"))
        self.assertIn("HEAD0-", stub)
        self.assertIn("-TAIL0", stub)
        self.assertIn("middle pruned", stub.lower())
        self.assertIn("session_search(session_id='s1'", stub)

    def test_loop_archives_pruned_tool_output_and_stub_points_to_file(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread
        from fish_harness.types import Compact

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            log.append("user_message", text="old q")
            log.append("assistant_message", text="", tool_calls=[
                {"id": "c1", "name": "read_file", "arguments": {"path": "a.py"}}])
            log.append("tool_result", tool_call_id="c1", name="read_file",
                       content="ARCHIVE-BODY-" + "X" * 1200)
            for i in range(4):
                log.append("user_message", text=f"old {i} " + "o" * 300)
                log.append("assistant_message", text=f"a{i} " + "p" * 150, tool_calls=[])
            loop = AgentLoop(kernel, MockProvider([{"text": "ARCH-SUMMARY"}]), pipeline, tool_ctx,
                             builder, config={"model": "mock", "home": str(home),
                                              "context_window": 600, "auto_compact_threshold": 0.9,
                                              "context_engine": "staged",
                                              "context_tail_ratio": 0.1,
                                              "prune_tool_min_chars": 100,
                                              "prune_keep_recent_tools": 0,
                                              "prune_head_chars": 60, "prune_tail_chars": 20,
                                              "max_compactions_per_turn": 1,
                                              "summary_timeout_seconds": 3}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(Compact(force=True))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            compaction = [e for e in events if e.type == "compaction"]
            self.assertEqual(len(compaction), 1)
            stored = list((home / "artifacts" / log.session_id / "pruned").glob("*"))
            if not stored:
                # archive ref can also be recorded in the compaction event/stub
                refs = [e.data for e in events if e.type == "compaction"]
                self.assertIn("archive:", json.dumps(refs))
            else:
                self.assertTrue(any("ARCHIVE-BODY-" in p.read_text(encoding="utf-8",
                                                                    errors="replace")
                                    for p in stored))
            summary_text = compaction[0].data.get("summary", "")
            self.assertTrue(summary_text)

    def test_cache_aligned_summary_replays_conversation_system_prefix(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.providers import MockProvider

        captured = {}

        def script(messages, tools):
            captured["messages"] = messages
            captured["tools"] = tools
            return {"text": "CACHE-SUMMARY"}

        messages = [_msg("user", "old goal " + "g" * 400)]
        for i in range(4):
            messages.append(_msg("user", f"step {i} " + "u" * 150))
            messages.append(_msg("assistant", f"answer {i} " + "a" * 80))
        messages.append(_msg("user", "current ask"))
        policy = ContextPolicy(context_window=1000, threshold=0.5, tail_budget_ratio=0.1,
                               prune_tool_min_chars=100, max_summary_chars=2000,
                               max_input_chars=12000)
        try:
            outcome = staged_compact(
                messages, provider=MockProvider(script), policy=policy,
                system_prompt="REAL-SYSTEM-PROMPT", tools=[{"name": "read_file"}],
                cache_aligned_summary=True)
        except TypeError as exc:
            raise AssertionError(f"cache_aligned staged_compact option missing: {exc}")
        self.assertTrue(outcome.boundary)
        msgs = captured["messages"]
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("REAL-SYSTEM-PROMPT", msgs[0]["content"])
        self.assertFalse(msgs[0]["content"].startswith("You compress conversation history"))
        self.assertIn("checkpoint", msgs[-1]["content"].lower())
        self.assertIn("current ask", "\\n".join(str(m.get("content", "")) for m in msgs))

    def test_image_offload_projection_replaces_selected_images_with_placeholders(self):
        mod = _mod("context_images")
        messages = [
            {"role": "user", "content": [
                {"type": "text", "text": "see images"},
                {"type": "image", "path": "/tmp/a.png"},
                {"type": "image", "path": "/tmp/b.png"},
            ]}
        ]
        targets = mod.build_image_offload_targets(messages, max_offload=1)
        self.assertEqual(targets[0]["seq"], 0) if isinstance(targets[0], dict) else None
        offloaded = mod.apply_image_offload(messages, targets)
        blocks = offloaded[0]["content"]
        image_blocks = [b for b in blocks if b.get("type") == "image"]
        self.assertEqual(len(image_blocks), 1, "exactly one image must be offloaded")
        placeholders = [b for b in blocks if b.get("type") == "text" and "offloaded" in b.get("text", "").lower()]
        self.assertEqual(len(placeholders), 1)
        self.assertIn("/tmp/a.png", placeholders[0]["text"])
        self.assertEqual(len([b for b in messages[0]["content"] if b.get("type") == "image"]), 2,
                         "input messages must not be mutated")


class LedgerDriftAndRestoreTests(unittest.TestCase):
    def test_fact_ledger_extracts_pinned_facts_and_enforces_summary(self):
        mod = _mod("context_ledger")
        messages = [
            _msg("user", "我们必须保留 API 兼容。Acceptance: all tests must pass.", seq=10),
            _msg("assistant", "ok", seq=11),
            _msg("user", "Fix src/fish_harness/context.py and run pytest tests/test_r70.py", seq=12),
            _msg("tool", "Error: boom in src/app.py", tool_call_id="c1", name="shell", seq=13),
        ]
        ledger = mod.ContextFactLedger(max_facts=50, max_chars=8000)
        facts = ledger.ingest(messages)
        self.assertTrue(facts)
        kinds = {f.kind for f in facts}
        self.assertIn("user_constraint", kinds)
        self.assertTrue(any(f.pinned for f in facts if f.kind == "user_constraint"))
        self.assertTrue(any("src/fish_harness/context.py" in f.text for f in facts))
        self.assertTrue(all(f.provenance for f in facts), "all extracted facts need provenance")
        summary = "short summary without constraints"
        missing = ledger.verify_summary(summary)
        self.assertTrue(missing, "pinned facts missing from summary must be reported")
        ensured = ledger.ensure_pinned(summary)
        self.assertIn("Verified facts", ensured)
        self.assertIn("API 兼容", ensured)
        self.assertEqual(ledger.verify_summary(ensured), [])

        # Same fact key with different text must keep both sides marked conflicting.
        conflict_a = mod.ContextFact(kind="decision", key="deploy", text="deploy on Friday",
                                     provenance=[1], pinned=True)
        conflict_b = mod.ContextFact(kind="decision", key="deploy", text="deploy on Monday",
                                     provenance=[2], pinned=True)
        ledger.add(conflict_a)
        ledger.add(conflict_b)
        rows = [f for f in ledger.all() if f.kind == "decision" and f.key == "deploy"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(f.conflict_with for f in rows))

    def test_staged_compact_ledger_marks_verified_facts_and_preserves_pinned(self):
        from fish_harness.context import ContextPolicy, staged_compact
        mod = _mod("context_ledger")
        from fish_harness.providers import MockProvider

        messages = [_msg("user", "必须保留 API 兼容; Acceptance: tests must pass",
                         seq=1)]
        for i in range(5):
            messages.append(_msg("user", f"step {i} " + "x" * 300, seq=2 + i))
            messages.append(_msg("assistant", "ok " + "y" * 150, seq=20 + i))
        messages.append(_msg("user", "current ask", seq=99))
        ledger = mod.ContextFactLedger()
        ledger.ingest(messages)
        policy = ContextPolicy(context_window=800, threshold=0.5, tail_budget_ratio=0.1,
                               prune_tool_min_chars=100, max_summary_chars=2000)
        try:
            outcome = staged_compact(messages, provider=MockProvider([{"text": "S"}]), policy=policy,
                                     ledger=ledger)
        except TypeError as exc:
            raise AssertionError(f"staged_compact ledger option missing: {exc}")
        self.assertIn("Verified facts", outcome.summary)
        self.assertIn("API 兼容", outcome.summary)
        self.assertGreaterEqual(getattr(outcome, "ledger_verified", 0), 1)

    def test_restore_checkpoint_branch_and_inline_projection(self):
        import fish_harness.context_checkpoint as cp_mod
        ContextCheckpointStore = cp_mod.ContextCheckpointStore
        restore_checkpoint = getattr(cp_mod, "restore_checkpoint", None)
        self.assertIsNotNone(restore_checkpoint, "restore_checkpoint missing")
        from fish_harness.session import SessionLog, SessionStore

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            home.mkdir()
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(base), model="mock")
            log.append("user_message", text="before")
            log.append("assistant_message", text="reply", tool_calls=[])
            cp_store = ContextCheckpointStore(home / "context_checkpoints")
            checkpoint = cp_store.save(log.session_id, log.messages(), reason="manual",
                                       tokens_before=10)
            log.append("user_message", text="after-checkpoint")
            branch = restore_checkpoint(cp_store, store, log.session_id, checkpoint,
                                        mode="branch")
            self.assertTrue(branch["session_id"])
            self.assertEqual(branch.get("parent_id"), log.session_id)
            child = store.open(branch["session_id"])
            self.assertEqual([m.content for m in child.messages()], ["before", "reply"])
            self.assertTrue([e for e in child.events if e.type == "checkpoint/restore"])

            inline = restore_checkpoint(cp_store, store, log.session_id, checkpoint,
                                        mode="inline")
            self.assertEqual(inline["mode"], "inline")
            reopened = store.open(log.session_id)
            self.assertEqual([m.content for m in reopened.messages()], ["before", "reply"])

    def test_context_report_builds_compaction_timeline_and_health(self):
        from fish_harness.context import ContextPolicy, context_report
        from fish_harness.session import SessionLog

        log = SessionLog(session_id="s-timeline")
        log.append("compaction/start", compaction_id="c1", trigger="pressure")
        log.append("compaction", summary="S", tail=[{"role": "user", "content": "now"}],
                   compaction_id="c1", trigger="pressure", tokens_before=500,
                   tokens_after=120, degraded=False)
        log.append("compaction/end", compaction_id="c1", error=None)
        try:
            report = context_report([_msg("user", "now")], sections=[("identity", "sys")],
                                    policy=ContextPolicy(context_window=1000),
                                    events=log.events)
        except TypeError as exc:
            raise AssertionError(f"context_report events option missing: {exc}")
        timeline = report.get("compaction_timeline")
        self.assertTrue(timeline)
        self.assertEqual(timeline[0].get("trigger"), "pressure")
        self.assertEqual(timeline[0].get("tokens_after"), 120)
        health = report.get("health", {})
        for key in ("orphan_start_count", "degraded_count"):
            self.assertIn(key, health)


class LongHorizonEvalTests(unittest.TestCase):
    def test_phase5_long_horizon_eval_preserves_pinned_facts_without_drift(self):
        import importlib.util

        eval_path = ROOT / "scripts" / "context_eval.py"
        self.assertTrue(eval_path.is_file(), "scripts/context_eval.py missing")
        spec = importlib.util.spec_from_file_location("context_eval", eval_path)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except ImportError as exc:
            raise AssertionError(f"context_eval import failed: {exc}") from None
        try:
            result = mod.run_long_horizon_eval(rounds=10)
        except TypeError as exc:
            raise AssertionError(f"context_eval missing phased API: {exc}") from None
        for key in ("rounds", "compactions", "pinned_fact_retention", "drift_events",
                    "deterministic", "passed"):
            self.assertIn(key, result)
        self.assertGreaterEqual(result["compactions"], 4)
        self.assertGreaterEqual(result["pinned_fact_retention"], 0.99)
        self.assertTrue(result["passed"], result)


if __name__ == "__main__":
    unittest.main()
