import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import tempfile

from fish_harness.kernel import Context
from fish_harness.session import SessionStore
from fish_harness.thread import Thread
from fish_harness.types import Interrupt, Shutdown, Steer, UserInput


def echo_engine(thread):
    while True:
        op = thread.next_op(timeout=2.0)
        if op is None or isinstance(op, Shutdown):
            thread.emit_event("thread_stopped")
            return
        if isinstance(op, UserInput):
            thread.emit_event("turn_started")
            thread.emit_event("user_message", text=op.text)
            steering = thread.take_steering()
            text = op.text
            if steering:
                text = text + "+" + "+".join(steering)
            thread.emit_event("assistant_message", text="echo:" + text, tool_calls=[])
            thread.emit_event("turn_completed")
        elif isinstance(op, Steer):
            thread.emit_event("steering_queued", text=op.text)
        elif isinstance(op, Interrupt):
            thread.clear_interrupt()
            thread.emit_event("turn_aborted", reason="interrupt")
        thread.mark_idle()


class ThreadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.ctx = Context()
        self.store = SessionStore(pathlib.Path(self.tmp.name) / "sessions")
        self.log = self.store.create(cwd="/tmp", model="mock")

    def test_submit_and_next_event_stream(self):
        thread = Thread(self.ctx, log=self.log, engine=echo_engine)
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("hello"))
        thread.wait_idle(timeout=3)
        events = thread.drain_events()
        types = [e.type for e in events]
        self.assertEqual(types, ["turn_started", "user_message", "assistant_message", "turn_completed"])
        self.assertEqual(events[2].data["text"], "echo:hello")
        # persisted in the session log as well
        persisted = [e.type for e in self.log.events]
        self.assertIn("assistant_message", persisted)
        self.assertEqual(self.log.messages()[-1].content, "echo:hello")

    def test_ctx_listeners_receive_thread_events(self):
        seen = []
        self.ctx.on("thread/event", lambda event=None: seen.append(event.type))
        thread = Thread(self.ctx, log=self.log, engine=echo_engine)
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("x"))
        thread.wait_idle(timeout=3)
        self.assertIn("assistant_message", seen)

    def test_steering_is_consumed_on_next_step(self):
        thread = Thread(self.ctx, log=self.log, engine=echo_engine)
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(UserInput("a"))
        thread.wait_idle(timeout=3)
        thread.drain_events()
        thread.submit(Steer("more"))
        thread.submit(UserInput("b"))
        thread.wait_idle(timeout=3)
        events = thread.drain_events()
        assistant = [e for e in events if e.type == "assistant_message"]
        self.assertEqual(len(assistant), 1)
        self.assertEqual(assistant[-1].data.get("text"), "echo:b+more")

    def test_interrupt_event(self):
        thread = Thread(self.ctx, log=self.log, engine=echo_engine)
        thread.start()
        self.addCleanup(thread.stop)
        thread.submit(Interrupt())
        thread.wait_idle(timeout=3)
        events = thread.drain_events()
        self.assertEqual([e.type for e in events], ["turn_aborted"])

    def test_shutdown_stops_engine(self):
        thread = Thread(self.ctx, log=self.log, engine=echo_engine)
        thread.start()
        thread.submit(Shutdown())
        thread.stop(timeout=3)
        self.assertFalse(thread.is_alive())

    def test_next_event_timeout_returns_none_when_idle(self):
        thread = Thread(self.ctx, log=self.log, engine=None)
        self.assertIsNone(thread.next_event(timeout=0.05))


if __name__ == "__main__":
    unittest.main()
