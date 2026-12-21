"""Summary route resilience: timeouts, fallback providers, refusal/overflow
classification and deterministic stall pinning (borrowed from Hermes).

A summary call is never allowed to block the agent loop forever.  Each provider
route runs in a daemon worker with a bounded timeout; a stalled route opens a
cooldown and after repeated timeouts the router pins a deterministic fallback
summary (empty text lets the caller use its deterministic digest).
"""
from __future__ import annotations

import inspect
import queue
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

_OVERFLOW_MARKERS = (
    "context length", "context_length", "maximum context", "context window",
    "too many tokens", "token limit", "tokens exceed", "context size",
    "prompt is too long", "input is too long", "reduce the length", "exceeds the context",
)
_REFUSAL_PATTERNS = (
    re.compile(r"^\s*i\s+(?:can't|cannot|won't|will not|am unable to)\b", re.I),
    re.compile(r"^\s*i'?m\s+sorry\b", re.I),
    re.compile(r"^\s*(?:抱歉|对不起|无法(?:完成|协助|提供)|不能(?:完成|协助))"),
)


@dataclass
class SummaryAttempt:
    route: str
    ok: bool
    kind: str = "ok"
    duration_ms: int = 0
    chars: int = 0
    error: str = ""

    def to_dict(self) -> dict:
        return {"route": self.route, "ok": self.ok, "kind": self.kind,
                "duration_ms": self.duration_ms, "chars": self.chars,
                "error": self.error[:200]}


@dataclass
class SummaryCallResult:
    text: str = ""
    route: str = ""
    attempts: list = field(default_factory=list)
    fallback_used: bool = False
    fallback_reason: str = ""
    deterministic_pin: bool = False
    finish_reason: str = ""
    tools_sent: bool = False
    cache_alignment: bool = False
    cancelled: bool = False


def route_name(provider) -> str:
    name = getattr(provider, "name", None)
    if isinstance(name, str) and name:
        return name
    model = getattr(provider, "model", None)
    if isinstance(model, str) and model:
        return f"{type(provider).__name__}:{model}"
    return type(provider).__name__


def classify_summary_error(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "timeout"
    text = f"{type(exc).__name__}: {exc}".lower()
    if "timed out" in text or "timeout" in text:
        return "timeout"
    if any(marker in text for marker in _OVERFLOW_MARKERS):
        return "overflow"
    if "401" in text or "403" in text or "unauthorized" in text or "invalid api key" in text:
        return "auth"
    if "429" in text or "quota" in text or "rate limit" in text or "insufficient" in text:
        return "quota"
    if "refusal" in text or "refused" in text:
        return "refusal"
    return "error"


def is_summary_refusal(text: str) -> bool:
    stripped = (text or "").strip()
    if not stripped or len(stripped) > 400:
        return False
    return any(pattern.search(stripped) for pattern in _REFUSAL_PATTERNS)


class SummaryCancelled(Exception):
    """Raised when a summary call is cancelled by its caller."""


def call_with_timeout(fn: Callable, timeout_seconds: float,
                      cancel_event: "threading.Event | None" = None):
    """Run ``fn`` in a daemon thread; raise TimeoutError without killing it.

    When ``cancel_event`` is provided the wait is aborted promptly on cancel
    (the in-flight worker is abandoned; providers that accept cancel_event also
    stop cooperatively).
    """
    if (not timeout_seconds or timeout_seconds <= 0) and cancel_event is None:
        return fn()
    box: queue.Queue = queue.Queue(maxsize=1)

    def worker():
        try:
            box.put(("ok", fn()))
        except BaseException as exc:  # noqa: BLE001 - propagated to caller
            box.put(("err", exc))

    thread = threading.Thread(target=worker, name="fish-summary-call", daemon=True)
    thread.start()
    deadline = (time.monotonic() + timeout_seconds) if timeout_seconds and timeout_seconds > 0 else None
    while True:
        if cancel_event is not None and cancel_event.is_set():
            raise SummaryCancelled("summary call cancelled")
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"summary call exceeded {timeout_seconds:.1f}s")
            wait = min(0.05, remaining) if cancel_event is not None else remaining
        else:
            wait = 0.05
        try:
            status, value = box.get(timeout=wait)
            break
        except queue.Empty:
            continue
    if status == "err":
        raise value
    return value


def _provider_accepts_cancel(provider) -> bool:
    try:
        sig = inspect.signature(getattr(provider, "complete"))
    except (AttributeError, TypeError, ValueError):
        return False
    return "cancel_event" in sig.parameters


class SummaryRouter:
    """Try summary providers in order with timeout, refusal and overflow retry."""

    def __init__(self, providers, timeout_seconds: float = 60.0,
                 max_timeout_streak: int = 2, cooldown_seconds: float = 120.0,
                 retry_overflow: bool = True, retry_factor: float = 0.5):
        self.providers = [p for p in (providers or []) if p is not None]
        self.timeout_seconds = max(0.0, float(timeout_seconds or 0))
        self.max_timeout_streak = max(1, int(max_timeout_streak or 1))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds or 0))
        self.retry_overflow = bool(retry_overflow)
        self.retry_factor = min(0.9, max(0.1, float(retry_factor or 0.5)))
        self._state = {
            id(p): {"timeout_streak": 0, "cooldown_until": 0.0, "failures": 0,
                    "last_kind": ""}
            for p in self.providers
        }
        self.last_result: SummaryCallResult | None = None

    def _now(self) -> float:
        return time.monotonic()

    def _in_cooldown(self, provider) -> bool:
        state = self._state.get(id(provider), {})
        return state.get("cooldown_until", 0.0) > self._now()

    def _mark_failure(self, provider, kind: str) -> None:
        state = self._state[id(provider)]
        state["failures"] = int(state.get("failures", 0)) + 1
        state["last_kind"] = kind
        if kind == "timeout":
            state["timeout_streak"] = int(state.get("timeout_streak", 0)) + 1
            if state["timeout_streak"] >= self.max_timeout_streak and self.cooldown_seconds > 0:
                state["cooldown_until"] = self._now() + self.cooldown_seconds
        else:
            state["timeout_streak"] = 0

    def _mark_success(self, provider) -> None:
        state = self._state[id(provider)]
        state["timeout_streak"] = 0
        state["cooldown_until"] = 0.0

    def complete(self, prompt_builder: Callable[[int], list], *, max_input_chars: int = 24000,
                 min_input_chars: int = 128, tools=None, send_tools: bool = False,
                 cancel_event=None) -> SummaryCallResult:
        """Run the summary call.

        ``prompt_builder(chars)`` returns the messages for a given input budget;
        it is called again with a smaller budget when a route reports context
        overflow.  Returns an empty text with ``deterministic_pin=True`` when
        every route is cooling down or stalled.
        """
        attempts: list[SummaryAttempt] = []
        result = SummaryCallResult(attempts=attempts)
        if cancel_event is not None and cancel_event.is_set():
            result.cancelled = True
            result.fallback_reason = "cancelled"
            self.last_result = result
            return result
        usable = [p for p in self.providers if not self._in_cooldown(p)]
        if not usable:
            result.deterministic_pin = True
            result.fallback_reason = "timeout_cooldown"
            self.last_result = result
            return result
        for provider in usable:
            name = route_name(provider)
            budget = max(200, int(max_input_chars or 0))
            overflow_retry_available = self.retry_overflow
            while True:
                started = time.monotonic()
                try:
                    messages = prompt_builder(budget)
                    supports_tools = bool(getattr(provider, "supports_tools", False))
                    tool_payload = list(tools or []) if (send_tools and tools and supports_tools) else []
                    if _provider_accepts_cancel(provider):
                        call_fn = lambda: provider.complete(messages, tool_payload,
                                                            cancel_event=cancel_event)
                    else:
                        call_fn = lambda: provider.complete(messages, tool_payload)
                    response = call_with_timeout(
                        call_fn, self.timeout_seconds, cancel_event=cancel_event)
                    if isinstance(response, dict):
                        raw_text = response.get("text", "")
                        finish_reason = str(response.get("finish_reason") or "")
                    else:
                        raw_text = getattr(response, "text", "")
                        finish_reason = str(getattr(response, "finish_reason", "") or "")
                    text = str(raw_text or "").strip()
                    elapsed = int((time.monotonic() - started) * 1000)
                    if not text:
                        kind = "empty"
                    elif is_summary_refusal(text):
                        kind = "refusal"
                    elif finish_reason.lower() in ("length", "max_tokens", "max-tokens"):
                        kind = "truncated"
                    else:
                        kind = "ok"
                    attempts.append(SummaryAttempt(route=name, ok=(kind in ("ok", "truncated")),
                                                   kind=kind, duration_ms=elapsed,
                                                   chars=len(text)))
                    if kind in ("ok", "truncated"):
                        self._mark_success(provider)
                        result.text = text
                        result.route = name
                        result.finish_reason = finish_reason
                        result.tools_sent = bool(tool_payload)
                        result.cache_alignment = bool(
                            send_tools and (not tools or (result.tools_sent and bool(
                                getattr(provider, "supports_tool_choice_none", False)))))
                        result.fallback_used = bool(attempts[:-1])
                        if attempts[:-1]:
                            result.fallback_reason = attempts[-2].kind
                        self.last_result = result
                        return result
                    self._mark_failure(provider, kind)
                    break
                except Exception as exc:  # noqa: BLE001 - classified below
                    elapsed = int((time.monotonic() - started) * 1000)
                    if isinstance(exc, SummaryCancelled) or (cancel_event is not None
                                                             and cancel_event.is_set()):
                        attempts.append(SummaryAttempt(route=name, ok=False, kind="cancelled",
                                                       duration_ms=elapsed, error="cancelled"))
                        result.cancelled = True
                        result.fallback_used = True
                        result.fallback_reason = "cancelled"
                        self.last_result = result
                        return result
                    kind = classify_summary_error(exc)
                    attempts.append(SummaryAttempt(route=name, ok=False, kind=kind,
                                                   duration_ms=elapsed,
                                                   error=f"{type(exc).__name__}: {exc}"))
                    self._mark_failure(provider, kind)
                    if kind == "overflow" and overflow_retry_available:
                        smaller = max(int(min_input_chars or 0), int(budget * self.retry_factor))
                        if smaller < budget:
                            overflow_retry_available = False
                            budget = smaller
                            continue
                    break
        # Every route failed (or was skipped).  If a timeout streak opened a
        # cooldown, mark deterministic pin so callers stop replaying stalls.
        result.fallback_used = True
        result.fallback_reason = attempts[-1].kind if attempts else "no_provider"
        result.deterministic_pin = any(
            state.get("cooldown_until", 0.0) > self._now() for state in self._state.values())
        self.last_result = result
        return result
