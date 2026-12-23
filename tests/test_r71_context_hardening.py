"""r71: context v2 hardening (meter wiring, ledger persistence, summary safety,
retention/archive index, section budgets, cache-aware pruning, locks, metrics, CLI)."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _msg(role, content, **kwargs):
    from fish_harness.types import Message
    return Message(role=role, content=content, **kwargs)


def _loop_ctx(root: pathlib.Path):
    from tests.test_r70_context_phases import _make_loop_ctx
    return _make_loop_ctx(root)


class MeterCatalogPolicyTests(unittest.TestCase):
    def test_model_catalog_route_policy_and_image_meter(self):
        from fish_harness.context import resolve_route_policy
        from fish_harness.context_meter import ContextMeter
        from fish_harness.model_catalog import resolve_model_limits

        limits = resolve_model_limits("openai", "gpt-4.1")
        self.assertEqual(limits["context_window"], 1047576)
        self.assertTrue(limits["known"])
        route = resolve_route_policy({"use_model_catalog": True}, "openai", "gpt-4.1")
        self.assertEqual(route["context_window"], 1047576)

        meter = ContextMeter({"context_window": 2000})
        messages = [{"role": "user", "content": [
            {"type": "text", "text": "look"},
            {"type": "image", "path": "/tmp/a.png"}]}]
        measured = meter.measure(messages, prompt_text="sys")
        self.assertEqual(measured.get("breakdown", {}).get("images"), 765)
        self.assertGreaterEqual(measured["current_tokens"], 765)

    def test_loop_meter_wiring_and_answered_route_summary_selection(self):
        from types import SimpleNamespace
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            loop = AgentLoop(kernel, MockProvider([]), pipeline, tool_ctx, builder,
                             config={"provider": "mock", "model": "mock",
                                     "home": str(home), "context_meter_v2": True,
                                     "context_window": 1000}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            log.append("user_message", text="上下文管理" * 100)
            log.append("assistant_message", text="answer", tool_calls=[])
            legacy_loop = AgentLoop(kernel, MockProvider([]), pipeline, tool_ctx, builder,
                                    config={"provider": "mock", "model": "mock",
                                            "home": str(home), "context_meter_v2": False,
                                            "context_window": 1000}, variables={})
            # Import path also has the meter estimate helper.
            self.assertGreater(loop._estimate_prompt_tokens(thread), 0)
            self.assertGreaterEqual(loop._estimate_prompt_tokens(thread),
                                    legacy_loop._estimate_prompt_tokens(thread) * 0.5)

            answered = MockProvider([])
            fake = SimpleNamespace(_answered_route_provider=answered)
            try:
                router = loop._summary_router(fake)
            except TypeError as exc:
                raise AssertionError(f"summary router thread argument missing: {exc}") from None
            self.assertIs(router.providers[0], answered,
                          "answered route provider must be the first summary route")


class LedgerSummarySafetyTests(unittest.TestCase):
    def test_loop_persists_ledger_versions_and_verified_facts(self):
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
            kernel, pipeline, tool_ctx, builder = _loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            log.append("user_message", text="必须保留 API 兼容; Acceptance: all tests must pass")
            for i in range(4):
                log.append("user_message", text=f"old {i} " + "x" * 320)
                log.append("assistant_message", text=f"ans {i} " + "y" * 160, tool_calls=[])
            loop = AgentLoop(kernel, MockProvider([{"text": "S"}, {"text": "S2"}]), pipeline,
                             tool_ctx, builder, config={
                                 "provider": "mock", "model": "mock", "home": str(home),
                                 "context_window": 1200, "auto_compact_threshold": 0.5,
                                 "context_engine": "staged", "context_tail_ratio": 0.1,
                                 "prune_tool_min_chars": 100, "max_compactions_per_turn": 1,
                                 "summary_timeout_seconds": 3}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(Compact(force=True))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            compaction = [e for e in events if e.type == "compaction"][0]
            self.assertGreaterEqual(compaction.data.get("ledger_facts") or 0, 1)
            self.assertGreaterEqual(compaction.data.get("ledger_verified") or 0, 1)
            self.assertIn("Verified facts", compaction.data.get("summary", ""))
            self.assertEqual(compaction.data.get("summary_version"), 1)
            ledger_path = home / "context_ledgers" / f"{log.session_id}.json"
            self.assertTrue(ledger_path.is_file())
            saved = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertTrue(saved.get("facts"))
            self.assertTrue(any(f.get("pinned") for f in saved["facts"]))
            if os.name != "nt":
                self.assertEqual(ledger_path.stat().st_mode & 0o777, 0o600)

    def test_summary_sanitizes_secrets_and_validates_schema(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.context_summary import sanitize_summary, validate_summary_structure
        from fish_harness.providers import MockProvider

        clean = sanitize_summary("key sk-ABCDEFGHIJKLMNOPQRSTUV and token: abcdefghijklmnop")
        self.assertGreaterEqual(clean["redacted"], 1)
        self.assertNotIn("ABCDEFGHIJKLMNOP", clean["text"])
        self.assertTrue(validate_summary_structure(
            "## Goal\nx\n## Open Tasks\ny", ["Goal", "Open Tasks"])["ok"])

        messages = [_msg("user", "old goal " + "g" * 500)]
        for i in range(4):
            messages.append(_msg("user", f"step {i} " + "u" * 140))
            messages.append(_msg("assistant", "a " + "z" * 80))
        messages.append(_msg("user", "now"))
        try:
            policy = ContextPolicy(context_window=1000, threshold=0.5, tail_budget_ratio=0.1,
                                   prune_tool_min_chars=100, max_summary_chars=3000,
                                   summary_schema_required=True,
                                   summary_required_sections=["Goal", "Open Tasks"])
        except TypeError as exc:
            raise AssertionError(f"summary schema policy options missing: {exc}") from None
        bad = staged_compact(messages, provider=MockProvider([{"text": "no headings here"}]),
                             policy=policy)
        self.assertFalse(getattr(bad, "summary_schema_ok", True))
        good = staged_compact(messages, provider=MockProvider([
            {"text": "## Goal\nx\n## Open Tasks\ny"}]))
        self.assertTrue(getattr(good, "summary_schema_ok", False))

    def test_cache_aligned_summary_capability_gating(self):
        from fish_harness.context import ContextPolicy, staged_compact

        captured = {}

        class CapProvider:
            name = "cap"
            supports_tools = True
            supports_tool_choice_none = True

            def complete(self, messages, tools):
                captured["messages"] = messages
                captured["tools"] = tools
                return {"text": "CAP-SUMMARY"}

        class NoCapProvider(CapProvider):
            supports_tools = False
            supports_tool_choice_none = False

        messages = [_msg("user", "old " + "q" * 900), _msg("user", "current")]
        policy = ContextPolicy(context_window=800, threshold=0.5, tail_budget_ratio=0.1,
                               prune_tool_min_chars=100, max_summary_chars=2000,
                               min_tail_messages=1)
        ok = staged_compact(messages, provider=CapProvider(), policy=policy,
                            system_prompt="SYS", tools=[{"name": "read_file"}],
                            cache_aligned_summary=True)
        self.assertTrue(getattr(ok, "tools_sent", False))
        self.assertTrue(getattr(ok, "cache_alignment", False))
        self.assertEqual(len(captured.get("tools") or []), 1)
        self.assertIn("SYS", captured["messages"][0]["content"])
        no = staged_compact(messages, provider=NoCapProvider(), policy=policy,
                            system_prompt="SYS", tools=[{"name": "read_file"}],
                            cache_aligned_summary=True)
        self.assertFalse(getattr(no, "tools_sent", False))
        self.assertFalse(getattr(no, "cache_alignment", False))


class RetentionSectionsAndPruningTests(unittest.TestCase):
    def test_retention_archive_index_search_and_checkpoint_redaction(self):
        from fish_harness.context_checkpoint import ContextCheckpointStore
        from fish_harness.context_retention import (index_archive, prune_tree,
                                                    redact_text, search_archives)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            artifacts = base / "artifacts"
            file1 = artifacts / "s1" / "pruned" / "1-x.txt"
            file1.parent.mkdir(parents=True)
            file1.write_text("SECRET-MARKER " + "x" * 200, encoding="utf-8")
            index_archive(artifacts, "s1", seq=1, name="read_file", path=file1,
                          chars=file1.stat().st_size)
            hits = search_archives(artifacts, "SECRET-MARKER", session_id="s1")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["name"], "read_file")
            time.sleep(0.05)
            report = prune_tree(artifacts, keep_files=0, max_age_seconds=0.000001)
            self.assertGreaterEqual(report["removed"], 1)

            redacted, count = redact_text("API_KEY=sk-ABCDEFGHIJKLMNOPQRSTUV")
            self.assertGreaterEqual(count, 1)
            self.assertNotIn("ABCDEFGHIJKLMNOP", redacted)

            store = ContextCheckpointStore(base / "context_checkpoints")
            try:
                path = store.save("s-red", [_msg("user", "token sk-ABCDEFGHIJKLMNOPQRSTUV")],
                                  redact=True)
            except TypeError as exc:
                raise AssertionError(f"checkpoint redaction option missing: {exc}") from None
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("ABCDEFGHIJKLMNOP", raw)
            restored = store.restore_messages(path)
            self.assertIn("[REDACTED]", restored[0].content)

    def test_section_budgets_shed_low_priority_sections_first(self):
        from fish_harness.context_sections import apply_section_budgets
        sections = [("identity", "I" * 500), ("project", "P" * 600),
                    ("skills_index", "S" * 900), ("repo_map", "R" * 1200),
                    ("git_status", "G" * 700)]
        result = apply_section_budgets(sections, {
            "section_budgets": {"identity": 1000, "project": 1000,
                                "skills_index": 1000, "repo_map": 1000,
                                "git_status": 1000},
            "sections_total_budget_chars": 2200})
        kept = {row["name"]: row["text"] for row in result["sections"]}
        self.assertTrue(kept["identity"], "identity must not be shed first")
        self.assertFalse(kept["repo_map"], "lowest priority repo_map should shed first")
        self.assertGreater(result["chars_saved"], 0)

    def test_cache_aware_prune_prefix_and_tail_tool_pairing(self):
        from fish_harness.context import prune_tool_outputs_with_meta, split_tail
        from fish_harness.types import ToolCall

        messages = [_msg("tool", "PROTECTED-" + "p" * 500, tool_call_id="c0", name="shell")]
        messages.append(_msg("user", "middle"))
        messages.append(_msg("assistant", "", tool_calls=[ToolCall("c1", "shell", {})]))
        messages.append(_msg("tool", "LATE-" + "l" * 500, tool_call_id="c1", name="shell"))
        try:
            out, count, _ = prune_tool_outputs_with_meta(
                messages, min_chars=100, keep_recent=0, session_id="s",
                cache_stable_prefix=1)
        except TypeError as exc:
            raise AssertionError(f"cache-stable pruning option missing: {exc}") from None
        self.assertEqual(count, 1)
        self.assertIn("PROTECTED-", out[0].content)
        self.assertTrue(out[3].content.startswith("[pruned shell output"))

        paired = [_msg("user", "old " + "o" * 500),
                  _msg("assistant", "", tool_calls=[ToolCall("c9", "shell", {})]),
                  _msg("tool", "RESULT-" + "r" * 800, tool_call_id="c9", name="shell"),
                  _msg("user", "now")]
        older, tail = split_tail(paired, budget_tokens=5, min_messages=1)
        if any(m.role == "tool" for m in tail):
            self.assertTrue(any(m.role == "assistant" and m.tool_calls for m in tail),
                            "tail must include the assistant call for a tool result")


class LocksMetricsCliTests(unittest.TestCase):
    def test_compression_lock_boot_mismatch_and_wait(self):
        from fish_harness.context_checkpoint import CompressionLock
        from fish_harness.context_runtime import boot_id
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            lock = CompressionLock(pathlib.Path(tmp))
            path = lock._path("s1")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"pid": os.getpid(), "boot_id": "old-boot",
                                        "session_id": "s1"}), encoding="utf-8")
            self.assertTrue(lock.acquire("s1", stale_after=99999, timeout=0.0))
            meta = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(meta.get("boot_id"), boot_id(),
                             "lock metadata must record boot_id")
            self.assertFalse(lock.acquire("s1", stale_after=99999, timeout=0.0))
            lock.release("s1")

    def test_context_metrics_report_timeline_and_cli_parser(self):
        from fish_harness.cli import build_parser
        from fish_harness.context import context_report
        from fish_harness.context_metrics import compute_context_metrics
        from fish_harness.session import SessionLog

        log = SessionLog(session_id="s-metrics")
        log.append("compaction/start", compaction_id="c1", trigger="pressure")
        log.append("compaction", summary="S", tail=[], compaction_id="c1",
                   trigger="pressure", tokens_before=900, tokens_after=200,
                   degraded=True, thrashed=True)
        log.append("compaction_blocked", reason="deterministic_fallback",
                   compaction_id="c2", trigger="pressure")
        log.append("compaction/end", compaction_id="c1", error=None)
        metrics = compute_context_metrics(log.events)
        self.assertEqual(metrics["compactions"], 1)
        self.assertEqual(metrics["tokens_saved"], 700)
        self.assertEqual(metrics["blocked_reasons"].get("deterministic_fallback"), 1)
        self.assertEqual(metrics["degraded"], 1)
        self.assertEqual(metrics["thrashed"], 1)
        report = context_report([_msg("user", "now")], events=log.events)
        self.assertEqual((report.get("metrics") or {}).get("compactions"), 1)
        parser = build_parser()
        try:
            args = parser.parse_args(["context", "--list-checkpoints", "--session", "s1"])
            args2 = parser.parse_args(["context", "--session", "s1", "--restore-checkpoint",
                                       "/tmp/x.json", "--restore-mode", "inline"])
        except SystemExit as exc:
            raise AssertionError(f"CLI checkpoint options missing: {exc}") from None
        self.assertTrue(args.list_checkpoints)
        self.assertEqual(args2.restore_mode, "inline")

    def test_thrash_cooldown_latch_blocks_auto_compaction(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            root = base / "project"
            home = base / "home"
            root.mkdir()
            home.mkdir()
            kernel, pipeline, tool_ctx, builder = _loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            for i in range(4):
                log.append("user_message", text=f"old {i} " + "x" * 400)
                log.append("assistant_message", text="a " + "y" * 200, tool_calls=[])
            loop = AgentLoop(kernel, MockProvider([{"text": "S"}]), pipeline, tool_ctx, builder,
                             config={"provider": "mock", "model": "mock",
                                     "home": str(home), "context_window": 500,
                                     "auto_compact_threshold": 0.4,
                                     "context_engine": "staged",
                                     "compaction_thrash_cooldown_seconds": 60.0},
                             variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            setter = getattr(loop, "_set_thrash_cooldown", None)
            if setter is None:
                raise AssertionError("thrash cooldown helper missing")
            setter(thread)
            self.assertFalse(loop._maybe_auto_compact(thread),
                             "active thrash cooldown must block automatic compaction")
            cooldown = home / "context_cooldowns" / f"{log.session_id}.json"
            self.assertTrue(cooldown.is_file())


if __name__ == "__main__":
    unittest.main()
