"""r86: regressions found by live (real-model) E2E verification.

1) Staged compaction summarizer prompt had no length budget, so real models
   exceeded max_summary_chars / produced summaries larger than the compacted
   range (summary_truncated / summary_not_smaller).
2) POST /sessions defaulted to model="echo" and _apply_session_overrides let a
   legacy "echo" placeholder override a real configured model, breaking
   side-chat and any session created without an explicit model.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


class _CaptureProvider:
    name = "capture"
    model = "capture-model"
    supports_tools = False

    def __init__(self, reply="short summary"):
        self.prompts: list = []
        self.reply = reply

    def complete(self, messages, tools=None, **kwargs):
        self.prompts.append(messages)
        return types.SimpleNamespace(text=self.reply, finish_reason="stop")


class SummaryBudgetTests(unittest.TestCase):
    def test_short_history_summary_prompt_carries_length_budget(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.types import Message
        messages = []
        for index in range(4):
            messages.append(Message(role="user", content=f"question {index} " + "细节 " * 40, seq=index * 2 + 1))
            messages.append(Message(role="assistant", content=f"answer {index} " + "内容 " * 60, seq=index * 2 + 2))
        policy = ContextPolicy(context_window=4000, tail_budget_ratio=0.1, min_tail_messages=1,
                               max_summary_chars=6000, max_input_chars=20000)
        provider = _CaptureProvider()
        outcome = staged_compact(messages, provider=provider, policy=policy)
        joined = "\n".join(str(m.get("content", "")) for prompt in provider.prompts for m in prompt)
        self.assertIn("Length budget:", joined)
        self.assertIn("keep the ENTIRE summary under", joined)
        self.assertTrue(outcome.boundary)
        self.assertLess(outcome.tokens_after, outcome.tokens_before)

    def test_length_budget_respects_max_summary_chars_cap(self):
        from fish_harness.context import ContextPolicy, staged_compact
        from fish_harness.types import Message
        messages = [Message(role="user", content="x" * 6000, seq=1),
                    Message(role="assistant", content="y" * 6000, seq=2),
                    Message(role="user", content="tail question", seq=3)]
        policy = ContextPolicy(context_window=4000, tail_budget_ratio=0.1, min_tail_messages=1,
                               max_summary_chars=500, max_input_chars=20000)
        provider = _CaptureProvider()
        staged_compact(messages, provider=provider, policy=policy)
        joined = "\n".join(str(m.get("content", "")) for prompt in provider.prompts for m in prompt)
        self.assertIn("under 500 characters", joined)


class SessionModelDefaultTests(unittest.TestCase):
    def test_session_creation_defaults_to_configured_model_and_provider(self):
        from fish_harness import desktop_api
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            work = base / "work"
            home.mkdir()
            work.mkdir()
            config = {
                "provider": "deepseek", "model": "deepseek-flash",
                "providers": {"deepseek": {"base_url": "https://api.deepseek.com/v1",
                                           "key_env": "DEEPSEEK_API_KEY",
                                           "default_model": "deepseek-flash"}},
            }
            (home / "config.json").write_text(json.dumps(config), encoding="utf-8")
            console = types.SimpleNamespace(home=str(home), cwd=str(work), config=config)
            status, row = desktop_api.dispatch(console, "POST", "sessions", {}, {"title": "x"})
            self.assertIn(status, (200, 201))
            self.assertEqual(row.get("model"), "deepseek-flash")
            self.assertEqual(row.get("provider"), "deepseek")

    def test_legacy_echo_placeholder_does_not_override_real_config(self):
        from fish_harness.desktop_api_helpers import _apply_session_overrides
        cfg = {"model": "deepseek-flash", "provider": "deepseek"}
        merged = _apply_session_overrides(cfg, {"model": "echo", "provider": "echo"})
        self.assertEqual((merged["model"], merged["provider"]), ("deepseek-flash", "deepseek"))
        # Explicit non-echo session overrides still win.
        merged2 = _apply_session_overrides(cfg, {"model": "deepseek-v4-pro", "provider": "deepseek"})
        self.assertEqual(merged2["model"], "deepseek-v4-pro")
        # Echo config keeps echo sessions working for tests/offline runs.
        echo_cfg = {"model": "echo", "provider": "echo"}
        merged3 = _apply_session_overrides(echo_cfg, {"model": "echo", "provider": "echo"})
        self.assertEqual((merged3["model"], merged3["provider"]), ("echo", "echo"))


if __name__ == "__main__":
    unittest.main()
