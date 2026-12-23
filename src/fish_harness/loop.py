"""Agent loop: condition-driven turn/step execution over a Thread.

Synthesizes Codex's condition-driven single loop, Claude Code's
gather/act/verify cycle (driven by tool calls) and Hermes' cache-stable
system prompt. Ops are drained from the Thread submission queue; every step
may inject steering, auto-compact and run hooks.

r5 additions: context warnings, manual/staged compaction with focus
instructions and compact_instructions, thrash guard, provider context-overflow
recovery, and prompt rebuild at compaction boundaries.

r66 additions (Hermes parity): provider-usage token accounting, typed summary
input, summary route timeout/fallback/refusal/cooldown, checkpoints and
per-session compression locks, post-tool prune-only events, idle compaction,
skill-body protection and recovery pointers for pruned tool outputs.
"""
from __future__ import annotations

import json
import os
import pathlib
import queue
import threading
import time
import uuid
import hashlib
from datetime import datetime, timezone

from .context_runtime import (owner_record, register_compaction,
                              unregister_compaction)
from .context_ledger import ContextFactLedger
from .context_images import prepare_messages_for_provider
from .context_meter import ContextMeter
from .context_retention import index_archive, prune_tree

from .compaction import compact, estimate_tokens, should_compact
from .context import (ContextPolicy, prune_tool_outputs_with_meta,
                      resolve_compaction_budget, resolve_route_policy,
                      resolve_threshold_tokens, split_tail, staged_compact)
from .context_accounting import ContextUsageStore, ContextUsageTracker
from .errors import classify_error
from .context_checkpoint import CompressionLock, ContextCheckpointStore
from .context_resilience import SummaryRouter
from .types import Compact, Interrupt, Message, Shutdown, Steer, UserInput

from .loop_utils import (DEFAULT_CONFIG, _OVERFLOW_MARKERS, _config_int, _config_float, _Interrupted,
                         _run_interruptible, is_context_overflow, _parse_iso)
from .loop_usage import LoopUsageMixin
from .loop_context import LoopContextMixin
from .loop_compaction import LoopCompactionMixin


class AgentLoop(LoopUsageMixin, LoopContextMixin, LoopCompactionMixin):
    def __init__(self, kernel, provider, pipeline, tool_ctx, prompt_builder,
                 config=None, hooks=None, variables=None, compaction_provider=None,
                 before_turn=None, **kwargs):
        self.kernel = kernel
        self.provider = provider
        self.pipeline = pipeline
        self.tool_ctx = tool_ctx
        self.prompt_builder = prompt_builder
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.hooks = hooks
        self.variables = variables or {}
        self.compaction_provider = compaction_provider
        self.before_turn = before_turn
        self._last_compaction_thrashed = False
        self._summary_router_obj = None


    def __call__(self, thread):
        try:
            while True:
                op = thread.next_op()
                if op is None:
                    break
                if isinstance(op, Shutdown):
                    thread.emit_event("thread_stopped")
                    break
                if isinstance(op, UserInput):
                    try:
                        self.run_turn(thread, op.text)
                    except Exception as exc:  # engine isolation: never kill the Thread
                        try:
                            from .errors import classify_error
                            info = classify_error(exc)
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            info = {}
                        payload = dict(info)
                        try:
                            from .errors import redact_text
                            raw_message = redact_text(f"{type(exc).__name__}: {exc}", 500)
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            raw_message = f"{type(exc).__name__}: {exc}"[:500]
                        payload["message"] = raw_message
                        payload.setdefault("code", "unknown_error")
                        payload.setdefault("category", "internal")
                        payload.setdefault("retryable", False)
                        thread.emit_event("error", **payload)
                        thread.emit_event("turn_aborted", reason="engine_error")
                elif isinstance(op, Steer):
                    thread.emit_event("steering_queued", text=op.text)
                elif isinstance(op, Interrupt):
                    already = bool(getattr(thread, "_abort_emitted", False))
                    thread.clear_interrupt()
                    if not already:
                        thread.emit_event("turn_aborted", reason="interrupt")
                elif isinstance(op, Compact):
                    try:
                        self.do_compact(thread, op.instructions, force=bool(getattr(op, "force", False)))
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                        info = classify_error(exc)
                        info["message"] = info.get("technical") or f"{type(exc).__name__}: {exc}"[:500]
                        thread.emit_event("error", **info)
                thread.mark_idle()
        finally:
            thread.mark_idle()


    def run_turn(self, thread, text: str):
        if self.before_turn is not None:
            try:
                self.before_turn()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                thread.emit_event("mcp_error", message=f"{type(exc).__name__}: {exc}"[:300])
        if self.hooks is not None:
            prompt_result = self.hooks.run("user_prompt_submit", {"text": text,
                                                                  "session_id": thread.session_id})
            if getattr(prompt_result, "blocked", False):
                thread.emit_event("turn_aborted", reason="user_prompt_blocked")
                return
        if self.config.get("context_references", True):
            try:
                from .context_refs import expand_context_references
                cwd = (getattr(thread, "cwd", None)
                       or getattr(self.tool_ctx, "cwd", None) or ".")
                expansion = expand_context_references(
                    text, cwd,
                    max_inline_chars=int(self.config.get("context_reference_max_chars", 20000) or 20000),
                    max_total_chars=int(self.config.get("context_reference_total_chars", 60000) or 60000))
                if expansion.references:
                    thread.emit_event("context_references", references=expansion.references,
                                      skipped=expansion.skipped)
                    text = expansion.expanded
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        idle_last_ts = ""
        if getattr(thread, "log", None) is not None and thread.log.events:
            idle_last_ts = thread.log.events[-1].ts
        thread.emit_event("turn_started")
        self._housekeeping(thread)
        if str(self.config.get("memory_refresh_policy") or "compact") == "turn":
            try:
                if hasattr(self.prompt_builder, "rebuild"):
                    self.prompt_builder.rebuild()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            self._record_prompt_snapshot(thread)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        self._last_compaction_thrashed = False
        try:
            setattr(thread, "_abort_emitted", False)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            setattr(thread, "_context_compaction_blocked", None)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        if idle_last_ts:
            self._maybe_idle_compact(thread, idle_last_ts)
        self._maybe_model_switch_compact(thread)
        thread.emit_event("user_message", text=text)
        steps = 0
        max_steps = int(self.config.get("max_steps", 50))
        max_compactions = max(0, int(self.config.get("max_compactions_per_turn", 1)))
        max_overflow_retries = max(0, int(self.config.get("overflow_recovery_retries", 1)))
        compactions = 0
        overflow_retries = 0
        while True:
            steps += 1
            if steps > max_steps:
                thread.emit_event("turn_aborted", reason="max_steps")
                return
            if thread.interrupted:
                thread.clear_interrupt()
                try:
                    setattr(thread, "_abort_emitted", True)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                thread.emit_event("turn_aborted", reason="interrupt")
                return
            for steer_text in thread.take_steering():
                thread.emit_event("user_message", text=steer_text)
            budget_verdict = self._budget_guard(thread)
            if budget_verdict == "block":
                thread.emit_event("turn_aborted", reason="budget")
                return
            if not getattr(thread, "_context_compaction_blocked", None):
                try:
                    self._maybe_micro_compact(thread)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            if (compactions < max_compactions and not self._last_compaction_thrashed
                    and not getattr(thread, "_context_compaction_blocked", None)):
                try:
                    compacted = self._maybe_auto_compact(thread)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                    try:
                        setattr(thread, "_context_compaction_blocked", "compaction_error")
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    thread.emit_event("compaction_failed", reason="exception",
                                      error=f"{type(exc).__name__}: {exc}"[:300],
                                      auto_reason="auto", stage="prepare")
                    compacted = False
                if compacted:
                    compactions += 1
            self._check_context_warning(thread)

            try:
                messages = self.build_messages(thread)
                if self.config.get("context_image_offload", True):
                    messages, image_report = prepare_messages_for_provider(
                        messages, self.provider, self.config)
                    if image_report.get("offloaded"):
                        thread.emit_event("image_offload", **image_report)
                estimated_prompt = self._estimate_prompt_tokens(thread)
                schemas = self.pipeline.registry.schemas(
                    toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
                thread.emit_event("step_started", step=steps)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                info = classify_error(exc)
                thread.emit_event("error", message=info.get("technical", "")[:500], **info)
                thread.emit_event("turn_aborted", reason="step_error")
                return
            try:
                cancel_event = threading.Event()
                from .models import _call_kwargs
                if self.config.get("stream_responses") and hasattr(self.provider, "complete_stream"):
                    def _on_delta(delta):
                        if delta:
                            thread.emit_event("assistant_delta", persist=False, text=str(delta))

                    def _on_reasoning(delta):
                        if delta:
                            thread.emit_event("reasoning_delta", persist=False, text=str(delta))

                    stream_kwargs = _call_kwargs(
                        self.provider, "complete_stream", model=self.config.get("model"),
                        cancel_event=cancel_event,
                        extra={"on_delta": _on_delta, "on_reasoning": _on_reasoning})
                    provider_call = lambda: self.provider.complete_stream(
                        messages, schemas, **stream_kwargs)
                else:
                    complete_kwargs = _call_kwargs(
                        self.provider, "complete", model=self.config.get("model"),
                        cancel_event=cancel_event)
                    provider_call = lambda: self.provider.complete(
                        messages, schemas, **complete_kwargs)
                response = _run_interruptible(thread, provider_call, cancel_event=cancel_event)
            except _Interrupted:
                thread.clear_interrupt()
                try:
                    setattr(thread, "_abort_emitted", True)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                thread.emit_event("turn_aborted", reason="interrupt")
                return
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                error_text = f"{type(exc).__name__}: {exc}"
                from .errors import redact_text as _redact_text
                safe_error = _redact_text(error_text, 300)
                if (self.config.get("context_engine") == "staged"
                        and overflow_retries < max_overflow_retries
                        and is_context_overflow(error_text)):
                    overflow_retries += 1
                    thread.emit_event("context_overflow_recovery", error=safe_error)
                    outcome_event = self.do_compact(
                        thread, instructions="provider reported context overflow; "
                                             "compact aggressively", auto_reason="overflow",
                        allow_degraded=bool(self.config.get(
                            "context_degraded_fallback_on_overflow", False)))
                    if outcome_event is not None and getattr(outcome_event, "type", "") == "compaction":
                        continue
                    thread.emit_event(
                        "context_overflow_unrecoverable", error=safe_error,
                        reason=getattr(outcome_event, "data", {}).get("reason", "compaction_failed"))
                    info = classify_error(exc)
                    info["message"] = info.get("technical") or error_text[:500]
                    thread.emit_event("error", **info)
                    thread.emit_event("turn_aborted", reason="provider_error")
                    return
                info = classify_error(exc)
                info["message"] = info.get("technical") or error_text[:500]
                thread.emit_event("error", **info)
                thread.emit_event("turn_aborted", reason="provider_error")
                return

            self._record_usage(thread, response, estimated_prompt)
            try:
                self._record_cost(thread, response)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            try:
                setattr(thread, "_answered_route", self._route_signature())
                setattr(thread, "_answered_route_provider", self.provider)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            calls = list(getattr(response, "tool_calls", None) or [])
            thread.emit_event(
                "assistant_message", text=getattr(response, "text", "") or "",
                tool_calls=[{"id": c.id, "name": c.name, "arguments": c.arguments} for c in calls])
            if not calls:
                pending_steer = thread.take_steering()
                if pending_steer:
                    for steer_text in pending_steer:
                        thread.emit_event("user_message", text=steer_text)
                    continue
                reason = "completed"
                if self.hooks is not None:
                    result = self.hooks.run("stop", {"text": getattr(response, "text", "") or "",
                                                     "session_id": thread.session_id})
                    if getattr(result, "blocked", False):
                        reason = "stop_hook"
                thread.emit_event("turn_completed", stop_reason=reason)
                return

            outcomes = self.pipeline.run_round(self.tool_ctx, calls)
            for outcome in outcomes:
                thread.emit_event("tool_result", tool_call_id=outcome.tool_call_id,
                                  name=outcome.name, content=outcome.content,
                                  is_error=outcome.is_error)
            if thread.interrupted:
                thread.clear_interrupt()
                try:
                    setattr(thread, "_abort_emitted", True)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                thread.emit_event("turn_aborted", reason="interrupt")
                return
            if (self.config.get("context_engine") == "staged"
                    and self.config.get("post_tool_prune", True)):
                self._maybe_post_tool_prune(thread)


    def build_messages(self, thread) -> list[dict]:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        system = self.prompt_builder.render(self.variables)
        try:
            self._maybe_record_prompt_snapshot(thread, system)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        messages = [{"role": "system", "content": system}]
        messages.extend(message.to_dict() for message in history)
        try:
            from .context_images import attach_image_references
            cwd = (getattr(thread, "cwd", None)
                   or getattr(self.tool_ctx, "cwd", None) or ".")
            messages = attach_image_references(messages, cwd, self.config)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return messages
