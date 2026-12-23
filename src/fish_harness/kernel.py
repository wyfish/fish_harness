"""Plugin kernel for fish_harness.

Synthesizes DeepSeek Harness's Cordis model ("everything is a plugin") in
lightweight Python:

* services: ``ctx.provide(name, value)`` / ``ctx.require(name)``
* events: ``emit`` (fan-out), ``bail`` (first non-None wins), ``serial``
  (ordered) and ``waterfall`` (around-middleware with a ``next()`` callback)
* effects: every registration returns a :class:`Disposable`; plugin and
  agent scopes unwind all of their registrations when disposed.

Child contexts shadow same-named services, receive their own dispatches and
bubble events upward to their parent (unless a handler raises
``StopPropagation``).
"""
from __future__ import annotations


class StopPropagation(Exception):
    """Raised by a handler to stop event bubbling to the parent context."""


class Disposable:
    """A handle that runs one cleanup callback at most once."""

    def __init__(self, callback=None):
        self._callback = callback
        self._disposed = False

    @property
    def disposed(self) -> bool:
        return self._disposed

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        if self._callback is not None:
            cb, self._callback = self._callback, None
            cb()


class _PluginScope:
    def __init__(self, ctx: "Context"):
        self.ctx = ctx

    def __enter__(self) -> "Context":
        return self.ctx

    def __exit__(self, *exc):
        self.ctx.dispose()
        return False


class Context:
    """Service container + typed event bus + reversible registrations."""

    def __init__(self, parent: "Context | None" = None, name: str = ""):
        self.parent = parent
        self.name = name
        self._services: dict[str, object] = {}
        self._listeners: dict[str, list] = {}
        self._children: list["Context"] = []
        self._disposables: list[Disposable] = []
        self._disposed = False

    # -- services ---------------------------------------------------------
    def has(self, name: str) -> bool:
        if name in self._services:
            return True
        return bool(self.parent and self.parent.has(name))

    def get(self, name: str, default=None):
        if name in self._services:
            return self._services[name]
        if self.parent is not None:
            return self.parent.get(name, default)
        return default

    def require(self, name: str):
        sentinel = object()
        value = self.get(name, sentinel)
        if value is sentinel:
            raise KeyError(name)
        return value

    def provide(self, name: str, value, dispose=None) -> Disposable:
        self._services[name] = value
        holder = self

        def _cleanup():
            if holder._services.get(name) is value:
                holder._services.pop(name, None)
            if dispose is not None:
                dispose()

        handle = Disposable(_cleanup)
        self._disposables.append(handle)
        return handle

    # -- events -----------------------------------------------------------
    def on(self, event_name: str, handler, prepend: bool = False) -> Disposable:
        bucket = self._listeners.setdefault(event_name, [])

        def _cleanup():
            if handler in bucket:
                bucket.remove(handler)

        holder = self
        if prepend:
            bucket.insert(0, handler)
        else:
            bucket.append(handler)
        handle = Disposable(_cleanup)
        holder._disposables.append(handle)
        return handle

    def _local(self, event_name: str) -> list:
        return list(self._listeners.get(event_name, ()))

    def emit(self, event_name: str, **payload) -> list:
        results = []
        for handler in self._local(event_name):
            try:
                results.append(handler(**payload))
            except StopPropagation:
                return results
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                # One broken listener must not kill the emitting thread/engine.
                continue
        if self.parent is not None:
            results.extend(self.parent.emit(event_name, **payload))
        return results

    def bail(self, event_name: str, **payload):
        try:
            for handler in self._local(event_name):
                result = handler(**payload)
                if result is not None:
                    return result
        except StopPropagation:
            return None
        if self.parent is not None:
            return self.parent.bail(event_name, **payload)
        return None

    def serial(self, event_name: str, **payload) -> list:
        try:
            results = [handler(**payload) for handler in self._local(event_name)]
        except StopPropagation:
            return []
        if self.parent is not None:
            results.extend(self.parent.serial(event_name, **payload))
        return results

    def waterfall(self, event_name: str, value, **payload):
        """Run handlers as around-middleware: handler(value, nxt, **payload)."""
        handlers = self._chain(event_name)
        if not handlers:
            if self.parent is not None:
                return self.parent.waterfall(event_name, value, **payload)
            return value

        def build(index: int):
            if index >= len(handlers):
                return lambda: value

            def call(v=value):
                return handlers[index](v, nxt_holder["next"], **payload)

            def nxt():
                return build(index + 1)()

            nxt_holder = {"next": lambda: build(index + 1)()}
            return call

        return build(0)()

    def _chain(self, event_name: str) -> list:
        local = self._local(event_name)
        if self.parent is None:
            return local
        return local + self.parent._chain(event_name)

    # -- scopes -----------------------------------------------------------
    def child(self, name: str = "") -> "Context":
        child = Context(self, name)
        self._children.append(child)
        return child

    def plugin(self, name: str) -> _PluginScope:
        return _PluginScope(self.child(name))

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        for child in reversed(self._children):
            child.dispose()
        self._children.clear()
        for handle in reversed(self._disposables):
            handle.dispose()
        self._disposables.clear()
        self._listeners.clear()
        self._services.clear()
