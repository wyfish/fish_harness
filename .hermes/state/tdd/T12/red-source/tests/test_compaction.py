import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.compaction import CompactionResult, compact, estimate_tokens, should_compact
from fish_harness.providers import (EchoProvider, MockProvider, ProviderResponse,
                                    make_provider, to_openai_tools)
from fish_harness.types import Message, ToolCall


class ProviderTests(unittest.TestCase):
    def test_mock_provider_script(self):
        provider = MockProvider([{"text": "one"}, ProviderResponse(tool_calls=[ToolCall("c1", "shell", {"command": "ls"})])])
        first = provider.complete([], [])
        self.assertEqual(first.text, "one")
        second = provider.complete([], [])
        self.assertEqual(second.tool_calls[0].name, "shell")
        self.assertTrue(provider.exhausted)

    def test_mock_provider_callable(self):
        seen = {}

        def script(messages, tools):
            seen["n"] = len(messages)
            return {"text": "ok"}

        provider = MockProvider(script)
        self.assertEqual(provider.complete([{"role": "user", "content": "hi"}], []).text, "ok")
        self.assertEqual(seen["n"], 1)

    def test_echo_provider(self):
        out = EchoProvider().complete([{"role": "user", "content": "ping"}], [])
        self.assertIn("ping", out.text)

    def test_to_openai_tools_shape(self):
        tools = to_openai_tools([{"name": "echo", "description": "d",
                                  "parameters": {"type": "object", "properties": {}}}])
        self.assertEqual(tools[0]["type"], "function")
        self.assertEqual(tools[0]["function"]["name"], "echo")

    def test_make_provider(self):
        self.assertIsInstance(make_provider({"provider": "mock"}), MockProvider)
        self.assertIsInstance(make_provider({"provider": "echo"}), EchoProvider)


class CompactionTests(unittest.TestCase):
    def test_estimate_and_threshold(self):
        messages = [Message(role="user", content="x" * 400)]
        self.assertGreater(estimate_tokens(messages), 100)
        self.assertFalse(should_compact(10, 1000, 0.8))
        self.assertTrue(should_compact(900, 1000, 0.8))
        self.assertFalse(should_compact(0, 0, 0.8))

    def test_compact_summarizes_older_messages_and_keeps_recent(self):
        messages = []
        for i in range(6):
            messages.append(Message(role="user", content=f"u{i}"))
            messages.append(Message(role="assistant", content=f"a{i}"))
        provider = MockProvider([{"text": "SUMMARY-1"}])
        result = compact(messages, provider=provider, keep_recent=4)
        self.assertIsInstance(result, CompactionResult)
        self.assertEqual(result.summary, "SUMMARY-1")
        self.assertEqual([m.content for m in result.kept],
                         ["u4", "a4", "u5", "a5"])
        self.assertEqual(result.summarized_messages, 8)
        self.assertTrue(result.boundary)

    def test_compact_fallback_without_provider(self):
        messages = [Message(role="user", content="do the thing")] * 6
        result = compact(messages, provider=None, keep_recent=2)
        self.assertIn("do the thing", result.summary)
        self.assertEqual(result.summarized_messages, 4)

    def test_compact_short_history_is_noop(self):
        messages = [Message(role="user", content="hi")]
        result = compact(messages, provider=MockProvider([]), keep_recent=4)
        self.assertFalse(result.boundary)
        self.assertEqual(len(result.kept), 1)

    def test_compaction_prunes_tool_results(self):
        messages = [Message(role="user", content="q")] * 2
        for i in range(5):
            messages.append(Message(role="assistant", content="", tool_calls=[ToolCall(f"c{i}", "shell", {})]))
            messages.append(Message(role="tool", content="X" * 500, tool_call_id=f"c{i}", name="shell"))
        result = compact(messages, provider=MockProvider([{"text": "S"}]), keep_recent=2)
        self.assertGreater(result.pruned_tool_results, 0)


if __name__ == "__main__":
    unittest.main()
