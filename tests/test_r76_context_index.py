"""r76: rebuildable SQLite context projection + incremental meter cache."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _seed_home(base: pathlib.Path):
    from fish_harness.session import SessionStore
    home = base / "home"
    home.mkdir()
    work = base / "work"
    work.mkdir()
    store = SessionStore(home / "sessions")
    log = store.create(cwd=str(work), model="mock")
    log.append("user_message", text="必须保留 API 兼容 delegation sa-0-abc123")
    log.append("assistant_message", text="", tool_calls=[
        {"id": "c1", "name": "shell", "arguments": {}}])
    log.append("tool_result", content="BIG OUTPUT " * 200, tool_call_id="c1", name="shell")
    log.append("tool_prune", replacements=[{"seq": 4, "content": "[pruned]"}],
               archived_tool_outputs=[{"seq": 4, "name": "shell",
                                       "path": str(home / "artifacts" / "s" / "4-shell.txt"),
                                       "chars": 2200}])
    log.append("compaction/start", compaction_id="c1")
    log.append("compaction", compaction_id="c1", trigger="pressure", auto_reason="pressure",
               tokens_before=5000, tokens_after=1200, degraded=False,
               checkpoint_depth=2, rehydrated=True, summary_route="mock",
               summary="SUMMARY alpha beta", archived_tool_outputs=[
                   {"seq": 4, "name": "shell",
                    "path": str(home / "artifacts" / "s" / "4-shell.txt"), "chars": 2200}])
    log.append("compaction/end", compaction_id="c1", error=None)
    log.append("checkpoint/restore", checkpoint_ref="/tmp/cp.json", mode="branch",
               messages=[{"role": "user", "content": "restored"}])
    # ledger file
    ledgers = home / "context_ledgers"
    ledgers.mkdir(parents=True, exist_ok=True)
    (ledgers / f"{log.session_id}.json").write_text(json.dumps({
        "facts": [{"kind": "user_constraint", "key": "k", "text": "必须保留 API 兼容",
                   "pinned": True, "provenance": [2], "fact_id": "f1", "confidence": 1.0}]
    }, ensure_ascii=False), encoding="utf-8")
    # archive index extra entry
    artifacts = home / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    (artifacts / "archive_index.jsonl").write_text(json.dumps({
        "session": log.session_id, "seq": 4, "name": "big.log",
        "path": str(artifacts / "big.log"), "chars": 9999}) + "\n", encoding="utf-8")
    return home, work, log


class ContextIndexTests(unittest.TestCase):
    def test_sync_projects_events_timeline_facts_artifacts_and_search(self):
        from fish_harness.context_index import ContextIndex
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home, _work, log = _seed_home(pathlib.Path(tmp))
            with ContextIndex(home) as index:
                result = index.sync_all()
                self.assertEqual(result["sessions"], 1)
                metrics = index.metrics(log.session_id)
                self.assertGreaterEqual(metrics["events"], 4)
                self.assertEqual(metrics["compactions"], 1)
                self.assertEqual(metrics["rehydrated"], 1)
                self.assertEqual(metrics["tokens_saved"], 3800)
                self.assertEqual(metrics["facts"], 1)
                self.assertEqual(metrics["pinned_facts"], 1)
                self.assertGreaterEqual(metrics["artifacts"], 1)
                timeline = index.timeline(log.session_id)
                self.assertEqual(len(timeline), 1)
                self.assertEqual(timeline[0]["tokens_before"], 5000)
                self.assertEqual(timeline[0]["checkpoint_depth"], 2)
                self.assertTrue(timeline[0]["rehydrated"])
                self.assertIn("SUMMARY", timeline[0]["summary_preview"])
                facts = index.facts(log.session_id)
                self.assertEqual(facts[0]["text"], "必须保留 API 兼容")
                self.assertEqual(facts[0]["pinned"], 1)
                artifacts = index.artifacts(log.session_id)
                names = {row["name"] for row in artifacts}
                self.assertIn("shell", names)
                self.assertIn("big.log", names)
                # second sync is a no-op thanks to size:mtime signature
                again = index.sync_session(log.session_id)
                self.assertFalse(again["indexed"])
                self.assertEqual(again["reason"], "unchanged")
                # FTS / search
                hit = index.search("big.log", session_id=log.session_id)
                self.assertTrue(hit["artifacts"], hit)
                fact_hit = index.search("API", session_id=log.session_id)
                self.assertTrue(fact_hit["facts"], fact_hit)
                # force LIKE fallback path
                index.fts_enabled = False
                fallback = index.search("API", session_id=log.session_id)
                self.assertTrue(fallback["facts"])
                self.assertTrue(index.search("big.log", session_id=log.session_id)["artifacts"])

    def test_rebuild_from_jsonl_truth_and_removed_session_cleanup(self):
        from fish_harness.context_index import ContextIndex
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home, _work, log = _seed_home(pathlib.Path(tmp))
            with ContextIndex(home) as index:
                index.sync_all()
                before = index.metrics(log.session_id)
            # delete the projection DB entirely; rebuild from JSONL + ledger + archive
            for suffix in ("", "-wal", "-shm"):
                path = home / f"context_index.db{suffix}"
                if path.exists():
                    path.unlink()
            with ContextIndex(home) as index:
                rebuilt = index.rebuild()
                self.assertTrue(rebuilt["rebuilt"])
                after = index.metrics(log.session_id)
                self.assertEqual(before["compactions"], after["compactions"])
                self.assertEqual(before["facts"], after["facts"])
                self.assertEqual(before["artifacts"], after["artifacts"])
                # append a new event to JSONL truth -> sync detects and updates
                from fish_harness.session import SessionStore
                reopened = SessionStore(home / "sessions").open(log.session_id)
                reopened.append("compaction", compaction_id="c2", trigger="manual",
                                tokens_before=900, tokens_after=300, degraded=True)
                self.assertTrue(index.sync_session(log.session_id)["indexed"])
                self.assertEqual(index.metrics(log.session_id)["compactions"], 2)
                self.assertEqual(index.metrics(log.session_id)["degraded"], 1)
                # removing the truth file removes its projection rows
                (home / "sessions" / f"{log.session_id}.jsonl").unlink()
                removed = index.sync_session(log.session_id)
                self.assertFalse(removed["indexed"])
                self.assertEqual(index.metrics(log.session_id)["sessions"], 0)
                self.assertEqual(index.timeline(log.session_id), [])

    def test_desktop_api_index_and_search_and_report_enrichment(self):
        from fish_harness import desktop_api, webui
        from fish_harness.agent import FishRuntime
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home, work, log = _seed_home(base)
            cfg = {"provider": "mock", "model": "mock", "context_index_enabled": True}
            console = webui.ConsoleServer(home, work, config=cfg)
            status, payload = desktop_api.dispatch(
                console, "GET", "/context/index", {"session": log.session_id}, {})
            self.assertEqual(status, 200, payload)
            self.assertEqual(payload["metrics"]["compactions"], 1)
            self.assertEqual(len(payload["timeline"]), 1)
            self.assertEqual(len(payload["facts"]), 1)
            status, result = desktop_api.dispatch(
                console, "GET", "/context/search", {"q": "API", "session": log.session_id}, {})
            self.assertEqual(status, 200, result)
            self.assertTrue(result["facts"])
            rt = FishRuntime(cwd=str(work), config=cfg, home=str(home))
            report = rt.context_report(log.session_id)
            self.assertIn("context_index", report)
            self.assertEqual(report["context_index"]["metrics"]["compactions"], 1)

    def test_loop_compaction_refreshes_index(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.context_index import ContextIndex
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            cfg = {"context_engine": "staged", "context_window": 400,
                   "context_tail_ratio": 0.1, "min_tail_messages": 1,
                   "max_summary_chars": 1600, "mock_script": [{"text": "summary one"}],
                   "context_index_enabled": True}
            rt = FishRuntime(cwd=str(base), config=cfg, home=str(home),
                             provider=MockProvider([{"text": "summary one"}]))
            th = rt.create_thread()
            th.log.append("user_message", text="必须保留 API 兼容 " + "seed " * 20)
            for i in range(6):
                th.log.append("user_message", text=f"turn {i} " + "context " * 60)
                th.log.append("assistant_message", text="ok " + "x " * 60)
            event = th.engine.do_compact(th, auto_reason="manual")
            self.assertEqual(event.type, "compaction", event.data)
            self.assertTrue((home / "context_index.db").exists())
            with ContextIndex(home) as index:
                self.assertEqual(index.metrics(th.session_id)["compactions"], 1)
                self.assertGreaterEqual(index.metrics(th.session_id)["facts"], 1)


class IncrementalMeterTests(unittest.TestCase):
    def test_incremental_meter_matches_full_meter_and_reuses_prefix(self):
        from fish_harness.context_meter import ContextMeter, IncrementalMeter
        cfg = {"context_window": 10000, "auto_compact_threshold": 0.8}
        history = [{"role": "user", "content": f"message {i} " + "x" * 40}
                   for i in range(6)]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cache = pathlib.Path(tmp) / "s.meter.json"
            incremental = IncrementalMeter(cfg)
            first = incremental.measure(history, cache_path=cache, prompt_text="sys",
                                        provider="p", model="m")
            full = ContextMeter(cfg).measure(history, prompt_text="sys", provider="p", model="m")
            self.assertEqual(first["current_tokens"], full["current_tokens"])
            self.assertEqual(first["breakdown"]["meter_cache"]["computed"], 6)
            self.assertTrue(cache.is_file())
            if os.name != "nt":
                self.assertEqual(oct(cache.stat().st_mode)[-3:], "600")
            # append one message: only the new suffix is folded
            second_history = history + [{"role": "assistant", "content": "new " * 20}]
            second = incremental.measure(second_history, cache_path=cache, prompt_text="sys",
                                         provider="p", model="m")
            self.assertEqual(second["breakdown"]["meter_cache"]["reused"], 6)
            self.assertEqual(second["breakdown"]["meter_cache"]["computed"], 1)
            full2 = ContextMeter(cfg).measure(second_history, prompt_text="sys",
                                             provider="p", model="m")
            self.assertEqual(second["current_tokens"], full2["current_tokens"])
            # edit in the middle invalidates the suffix after the change
            edited = list(second_history)
            edited[1] = {"role": "user", "content": "changed content"}
            third = incremental.measure(edited, cache_path=cache, prompt_text="sys",
                                        provider="p", model="m")
            self.assertEqual(third["breakdown"]["meter_cache"]["reused"], 1)
            edited_full = ContextMeter(cfg).measure(edited, prompt_text="sys",
                                                   provider="p", model="m")
            self.assertEqual(third["current_tokens"], edited_full["current_tokens"])
            # corrupt cache falls back to full recompute
            cache.write_text("{not json", encoding="utf-8")
            recovered = incremental.measure(edited, cache_path=cache, prompt_text="sys",
                                            provider="p", model="m")
            self.assertEqual(recovered["breakdown"]["meter_cache"]["reused"], 0)
            self.assertEqual(recovered["current_tokens"], edited_full["current_tokens"])

    def test_loop_meter_cache_checkpoint_written(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            rt = FishRuntime(cwd=str(base), config={
                "provider": "mock", "model": "mock", "context_meter_v2": True,
                "context_meter_cache": True, "home": str(home)},
                home=str(home), provider=MockProvider([{"text": "ok"}]))
            th = rt.create_thread()
            history = [{"role": "user", "content": "a" * 100},
                       {"role": "assistant", "content": "b" * 100}]
            first = th.engine._measure_meter(history, prompt_text="sys",
                                            session_id=th.session_id)
            cache = home / "context_usage" / f"{th.session_id}.meter.json"
            self.assertTrue(cache.is_file())
            self.assertEqual(first["breakdown"]["meter_cache"]["computed"], 2)
            second = th.engine._measure_meter(history + [{"role": "user", "content": "c"}],
                                              prompt_text="sys", session_id=th.session_id)
            self.assertEqual(second["breakdown"]["meter_cache"]["reused"], 2)
            self.assertEqual(second["breakdown"]["meter_cache"]["computed"], 1)


if __name__ == "__main__":
    unittest.main()
