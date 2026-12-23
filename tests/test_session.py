import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import tempfile

from fish_harness.session import SessionStore
from fish_harness.types import Message, ToolCall


class SessionLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.store = SessionStore(pathlib.Path(self.tmp.name) / "sessions")

    def test_create_writes_session_created_and_metadata(self):
        log = self.store.create(cwd="/tmp/proj", model="mock-a")
        self.assertTrue(log.session_id)
        self.assertEqual(len(log.events), 1)
        self.assertEqual(log.events[0].type, "session_created")
        self.assertEqual(log.events[0].data.get("cwd"), "/tmp/proj")
        self.assertEqual(log.events[0].data.get("model"), "mock-a")
        self.assertTrue(log.path.is_file())

    def test_append_sequence_is_monotonic_and_persisted(self):
        log = self.store.create(cwd="/tmp", model="m")
        log.append("user_message", text="hello")
        log.append("assistant_message", text="hi", tool_calls=[])
        self.assertEqual([e.seq for e in log.events], [1, 2, 3])
        reopened = self.store.open(log.session_id)
        self.assertEqual([e.type for e in reopened.events],
                         ["session_created", "user_message", "assistant_message"])

    def test_messages_projection_roles_and_tool_calls(self):
        log = self.store.create(cwd="/tmp", model="m")
        log.append("turn_started")
        log.append("user_message", text="read file")
        log.append("assistant_message", text="", tool_calls=[
            {"id": "c1", "name": "read_file", "arguments": {"path": "a.txt"}}])
        log.append("tool_result", tool_call_id="c1", name="read_file", content="data", is_error=False)
        log.append("assistant_message", text="done", tool_calls=[])
        msgs = log.messages()
        self.assertEqual([m.role for m in msgs], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(msgs[1].tool_calls[0].name, "read_file")
        self.assertEqual(msgs[1].tool_calls[0].arguments, {"path": "a.txt"})
        self.assertEqual(msgs[2].tool_call_id, "c1")
        self.assertEqual(msgs[2].content, "data")
        self.assertEqual(msgs[3].content, "done")

    def test_compaction_replaces_prior_messages_with_summary(self):
        log = self.store.create(cwd="/tmp", model="m")
        log.append("user_message", text="old task")
        log.append("assistant_message", text="old answer", tool_calls=[])
        log.append("compaction", summary="SUMMARY-XYZ", pruned=2)
        log.append("user_message", text="new task")
        msgs = log.messages()
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0].role, "user")
        self.assertIn("SUMMARY-XYZ", msgs[0].content)
        self.assertEqual(msgs[1].content, "new task")

    def test_fork_creates_independent_child_session(self):
        log = self.store.create(cwd="/tmp", model="m")
        log.append("user_message", text="base")
        fork = self.store.fork(log.session_id)
        self.assertNotEqual(fork.session_id, log.session_id)
        self.assertEqual(fork.parent_id, log.session_id)
        fork.append("user_message", text="fork-only")
        self.assertEqual(len(log.events), 2)
        self.assertEqual(len(fork.events), 3)
        self.assertEqual([m.content for m in log.messages()], ["base"])
        self.assertEqual([m.content for m in fork.messages()], ["base", "fork-only"])

    def test_list_sessions_and_unknown_id(self):
        a = self.store.create(cwd="/tmp", model="m")
        b = self.store.create(cwd="/tmp", model="m")
        self.assertEqual(sorted(self.store.list()), sorted([a.session_id, b.session_id]))
        with self.assertRaises(KeyError):
            self.store.open("does-not-exist")

    def test_message_to_dict_roundtrip(self):
        msg = Message(role="assistant", content="", tool_calls=[ToolCall("c1", "shell", {"command": "ls"})])
        data = msg.to_dict()
        self.assertEqual(data.get("role"), "assistant")
        self.assertEqual((data.get("tool_calls") or [{}])[0].get("function", {}).get("name"), "shell")
        restored = Message.from_dict(data)
        self.assertEqual([c.arguments for c in restored.tool_calls], [{"command": "ls"}])
        tool_msg = Message(role="tool", content="out", tool_call_id="c1", name="shell")
        self.assertEqual(tool_msg.to_dict().get("tool_call_id"), "c1")


if __name__ == "__main__":
    unittest.main()
