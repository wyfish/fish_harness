import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.kernel import Context


class KernelServiceTests(unittest.TestCase):
    def test_provide_require_and_dispose(self):
        ctx = Context()
        handle = ctx.provide("model", "gpt-x")
        self.assertTrue(ctx.has("model"))
        self.assertEqual(ctx.require("model"), "gpt-x")
        self.assertEqual(ctx.get("missing", "fallback"), "fallback")
        handle.dispose()
        self.assertFalse(ctx.has("model"))
        with self.assertRaises(KeyError):
            ctx.require("model")

    def test_require_missing_raises_key_error(self):
        ctx = Context()
        with self.assertRaises(KeyError):
            ctx.require("nope")


class KernelEventTests(unittest.TestCase):
    def test_emit_returns_all_handler_results(self):
        ctx = Context()
        ctx.on("ping", lambda **kw: "a")
        ctx.on("ping", lambda **kw: "b")
        self.assertEqual(ctx.emit("ping"), ["a", "b"])

    def test_bail_returns_first_non_none(self):
        ctx = Context()
        ctx.on("decide", lambda **kw: None)
        ctx.on("decide", lambda **kw: "first")
        ctx.on("decide", lambda **kw: "second")
        self.assertEqual(ctx.bail("decide"), "first")

    def test_serial_runs_in_registration_order(self):
        ctx = Context()
        seen = []
        ctx.on("step", lambda **kw: seen.append("1"))
        ctx.on("step", lambda **kw: seen.append("2"))
        ctx.serial("step")
        self.assertEqual(seen, ["1", "2"])

    def test_waterfall_middleware_order_and_transform(self):
        ctx = Context()
        log = []

        def outer(value, nxt, **kw):
            log.append("outer-pre")
            out = nxt() + "|outer"
            log.append("outer-post")
            return out

        def inner(value, nxt, **kw):
            log.append("inner-pre")
            out = nxt() + "|inner"
            log.append("inner-post")
            return out

        ctx.on("shape", outer)
        ctx.on("shape", inner)
        result = ctx.waterfall("shape", "base")
        self.assertEqual(result, "base|inner|outer")
        self.assertEqual(log, ["outer-pre", "inner-pre", "inner-post", "outer-post"])

    def test_waterfall_short_circuit(self):
        ctx = Context()
        called = []
        ctx.on("shape", lambda v, nxt, **kw: "blocked")
        ctx.on("shape", lambda v, nxt, **kw: called.append(True) or nxt())
        self.assertEqual(ctx.waterfall("shape", "base"), "blocked")
        self.assertEqual(called, [])

    def test_listener_disposable_unregisters(self):
        ctx = Context()
        handle = ctx.on("ping", lambda **kw: "a")
        handle.dispose()
        self.assertEqual(ctx.emit("ping"), [])


class KernelScopeTests(unittest.TestCase):
    def test_child_shadows_service_and_dispose_restores(self):
        parent = Context()
        parent.provide("model", "parent-model")
        child = parent.child("agent-1")
        child.provide("model", "child-model")
        self.assertEqual(child.require("model"), "child-model")
        self.assertEqual(parent.require("model"), "parent-model")
        child.dispose()
        self.assertEqual(child.require("model"), "parent-model")

    def test_child_listener_unwinds_with_scope(self):
        parent = Context()
        hits = []
        parent.on("ping", lambda **kw: hits.append("parent"))
        child = parent.child("agent-1")
        child.on("ping", lambda **kw: hits.append("child"))
        child.emit("ping")
        self.assertEqual(hits, ["child", "parent"])
        hits.clear()
        child.dispose()
        child.emit("ping")
        self.assertEqual(hits, ["parent"])

    def test_plugin_context_disposes_registrations(self):
        ctx = Context()
        with ctx.plugin("tools") as plug:
            plug.provide("tool.x", 1)
            self.assertTrue(plug.has("tool.x"))
        self.assertFalse(plug.has("tool.x"))
        self.assertFalse(ctx.has("tool.x"))

    def test_context_dispose_unwinds_children(self):
        ctx = Context()
        child = ctx.child("c")
        child.provide("a", 1)
        ctx.dispose()
        self.assertFalse(child.has("a"))


if __name__ == "__main__":
    unittest.main()
