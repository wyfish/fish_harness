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

DEFAULT_CONFIG = {
    "model": "mock",
    "context_window": 128000,
    "auto_compact_threshold": 0.8,
    "max_steps": 50,
    "toolsets": None,
    "denied_tools": None,
    "typed_summary_input": True,
    "protect_skill_outputs": True,
    "post_tool_prune": True,
    "post_tool_prune_threshold": 0.75,
    "idle_compaction_seconds": 0.0,
    "summary_timeout_seconds": 90.0,
    "summary_fallback_to_main": True,
    "context_checkpoint_before_compress": True,
    "context_checkpoint_required": False,
    "context_degraded_fallback": False,
    "context_degraded_fallback_on_overflow": False,
    "injected_plan_max_chars": 4000,
    "model_switch_compaction": False,
    "route_policies": [],
    "cache_aligned_summary": False,
    "context_meter_v2": True,
    "summary_schema_required": False,
    "summary_required_sections": [],
    "summary_use_answered_route": True,
    "prune_head_chars": 0,
    "prune_tail_chars": 0,
    "cache_stable_prefix": 0,
    "compaction_thrash_cooldown_seconds": 60.0,
    "context_checkpoint_redact": False,
    "context_checkpoint_max_age_seconds": 2592000.0,
    "context_checkpoint_max_bytes": 0,
    "artifact_retention_seconds": 2592000.0,
    "artifact_max_total_bytes": 524288000,
    "context_checkpoint_keep": 20,
    "compression_lock_stale_seconds": 600.0,
    "dynamic_token_accounting": True,
    "max_summary_depth": 6,
    "ledger_reground_every": 4,
    "micro_compaction_enabled": False,
    "micro_compaction_threshold": 0.55,
    "handoff_on_model_switch": False,
    "native_compaction_margin": 8192,
    "context_index_enabled": True,
    "context_meter_cache": True,
    "context_image_blocks": True,
    "model_pricing": {},
    "session_budget_usd": 0.0,
    "daily_budget_usd": 0.0,
    "agent_budgets": {},
    "cost_warn_ratio": 0.8,
    "fallback_failure_threshold": 3,
    "fallback_cooldown_seconds": 30.0,
    "fallback_max_errors": 100,
    "session_log_warn_bytes": 67108864,
    "prompt_snapshot_enabled": True,
    "prompt_snapshot_max_files": 200,
}

def _config_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _config_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


_OVERFLOW_MARKERS = (
    "context length", "context_length", "maximum context", "context window",
    "too many tokens", "token limit", "tokens exceed", "context size",
    "prompt is too long", "input is too long", "reduce the length", "exceeds the context",
)


class _Interrupted(Exception):
    """Raised when an in-flight provider call is stopped by a user interrupt."""


def _run_interruptible(thread, fn, poll: float = 0.05, cancel_event=None):
    """Run ``fn`` in a worker thread while polling ``thread.interrupted``.

    When interrupted, ``cancel_event`` is set so provider HTTP/SSE calls can
    abort their in-flight socket instead of running until timeout.
    """
    box: queue.Queue = queue.Queue(maxsize=1)

    def worker():
        try:
            box.put(("ok", fn()))
        except BaseException as exc:  # noqa: BLE001 - propagated to caller
            box.put(("err", exc))

    worker_thread = threading.Thread(target=worker, name="fish-provider-call", daemon=True)
    worker_thread.start()
    while True:
        if thread.interrupted:
            if cancel_event is not None:
                cancel_event.set()
            raise _Interrupted()
        try:
            status, value = box.get(timeout=poll)
            break
        except queue.Empty:
            continue
    if status == "err":
        raise value
    return value


def is_context_overflow(text: str) -> bool:
    lowered = str(text or "").lower()
    return any(marker in lowered for marker in _OVERFLOW_MARKERS)


def _parse_iso(ts: str) -> datetime | None:
    try:
        value = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


class AgentLoop:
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

    # -- engine entry -----------------------------------------------------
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
                        except Exception:
                            info = {}
                        payload = dict(info)
                        try:
                            from .errors import redact_text
                            raw_message = redact_text(f"{type(exc).__name__}: {exc}", 500)
                        except Exception:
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
                    except Exception as exc:
                        info = classify_error(exc)
                        info["message"] = info.get("technical") or f"{type(exc).__name__}: {exc}"[:500]
                        thread.emit_event("error", **info)
                thread.mark_idle()
        finally:
            thread.mark_idle()

    # -- turn -------------------------------------------------------------
    def run_turn(self, thread, text: str):
        if self.before_turn is not None:
            try:
                self.before_turn()
            except Exception as exc:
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
            except Exception:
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
            except Exception:
                pass
        try:
            self._record_prompt_snapshot(thread)
        except Exception:
            pass
        self._last_compaction_thrashed = False
        try:
            setattr(thread, "_abort_emitted", False)
        except Exception:
            pass
        try:
            setattr(thread, "_context_compaction_blocked", None)
        except Exception:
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
                except Exception:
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
                except Exception:
                    pass
            if (compactions < max_compactions and not self._last_compaction_thrashed
                    and not getattr(thread, "_context_compaction_blocked", None)):
                try:
                    compacted = self._maybe_auto_compact(thread)
                except Exception as exc:
                    try:
                        setattr(thread, "_context_compaction_blocked", "compaction_error")
                    except Exception:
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
            except Exception as exc:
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
                except Exception:
                    pass
                thread.emit_event("turn_aborted", reason="interrupt")
                return
            except Exception as exc:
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
            except Exception:
                pass
            try:
                setattr(thread, "_answered_route", self._route_signature())
                setattr(thread, "_answered_route_provider", self.provider)
            except Exception:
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
                except Exception:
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
        except Exception:
            pass
        messages = [{"role": "system", "content": system}]
        messages.extend(message.to_dict() for message in history)
        try:
            from .context_images import attach_image_references
            cwd = (getattr(thread, "cwd", None)
                   or getattr(self.tool_ctx, "cwd", None) or ".")
            messages = attach_image_references(messages, cwd, self.config)
        except Exception:
            pass
        return messages

    # -- usage accounting -------------------------------------------------
    def _home(self) -> str:
        home = self.config.get("home")
        return str(home) if home else ""

    def _usage_store(self) -> ContextUsageStore | None:
        home = self._home()
        if not home:
            return None
        return ContextUsageStore(pathlib.Path(home) / "context_usage")

    def _tracker(self, thread) -> ContextUsageTracker:
        store = self._usage_store()
        session_id = getattr(thread, "session_id", None) or ""
        tracker = getattr(thread, "_context_usage_tracker", None)
        if tracker is not None:
            # Pick up out-of-band resets (e.g. inline checkpoint restore) written
            # to the persisted usage store while this thread stayed alive.
            if store is not None and session_id:
                stamp = None
                try:
                    path = store._path(session_id)
                    if path.is_file():
                        stamp = path.stat().st_mtime_ns
                except Exception:
                    stamp = None
                known = getattr(thread, "_context_usage_stamp", None)
                if stamp is not None and stamp != known:
                    try:
                        fresh = store.load(session_id)
                    except Exception:
                        fresh = None
                    if fresh is not None:
                        tracker = fresh
                        setattr(thread, "_context_usage_tracker", tracker)
                        setattr(thread, "_context_usage_stamp", stamp)
            return tracker
        tracker = None
        if store is not None and session_id:
            try:
                tracker = store.load(session_id)
            except Exception:
                tracker = None
        if tracker is None:
            tracker = ContextUsageTracker(model=str(self.config.get("model") or ""))
        if not tracker.model:
            tracker.model = str(self.config.get("model") or "")
        try:
            setattr(thread, "_context_usage_tracker", tracker)
            if store is not None and session_id:
                path = store._path(session_id)
                if path.is_file():
                    setattr(thread, "_context_usage_stamp", path.stat().st_mtime_ns)
        except Exception:
            pass
        return tracker

    def _persist_usage(self, thread) -> None:
        store = self._usage_store()
        session_id = getattr(thread, "session_id", None) or ""
        if store is None or not session_id:
            return
        try:
            path = store.save(session_id, self._tracker(thread))
            try:
                setattr(thread, "_context_usage_stamp", path.stat().st_mtime_ns)
            except Exception:
                pass
        except Exception:
            pass

    def _record_usage(self, thread, response, estimated_prompt: int) -> bool:
        if not self.config.get("dynamic_token_accounting", True):
            return False
        tracker = self._tracker(thread)
        updated = tracker.update_from_response(getattr(response, "usage", None) or {},
                                               estimated_prompt_tokens=estimated_prompt)
        if updated:
            self._persist_usage(thread)
        return updated

    def _maybe_record_prompt_snapshot(self, thread, rendered: str) -> dict | None:
        import hashlib
        sha = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
        if getattr(thread, "_last_prompt_sha", "") == sha:
            return None
        result = self._record_prompt_snapshot(thread, rendered=rendered)
        try:
            setattr(thread, "_last_prompt_sha", sha)
        except Exception:
            pass
        return result

    def _record_prompt_snapshot(self, thread, rendered: str | None = None) -> dict:
        if rendered is None:
            rendered = self.prompt_builder.render(self.variables)
        import hashlib
        import json as _json
        from .prompt import resolve_variables
        from .prompts import prompt_versions

        sha = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
        versions = prompt_versions()
        sections: list[dict] = []
        builder = getattr(getattr(self.prompt_builder, "_builder", None), "_sections", None) or []
        for section in builder:
            try:
                content = resolve_variables(section.content, self.variables)
            except Exception:
                content = section.content
            sections.append({
                "name": section.name,
                "priority": section.priority,
                "chars": len(content),
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            })
        snapshot_path = ""
        if self.config.get("prompt_snapshot_enabled", True):
            home = self._home()
            session_id = getattr(thread, "session_id", None) or ""
            if home and session_id:
                try:
                    directory = pathlib.Path(home) / "prompt_snapshots" / session_id
                    directory.mkdir(parents=True, exist_ok=True)
                    path = directory / f"{sha[:16]}.json"
                    if not path.is_file():
                        payload = {
                            "version": 1,
                            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "session_id": session_id,
                            "model": str(self.config.get("model") or ""),
                            "rendered_sha256": sha,
                            "template_versions": versions,
                            "sections": sections,
                            "rendered_text": rendered,
                        }
                        tmp = path.with_suffix(".json.tmp")
                        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                        try:
                            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                                _json.dump(payload, handle, ensure_ascii=False, indent=2)
                        finally:
                            try:
                                os.chmod(tmp, 0o600)
                            except OSError:
                                pass
                        os.replace(tmp, path)
                    snapshot_path = str(path)
                    try:
                        keep = max(1, int(self.config.get("prompt_snapshot_max_files", 200) or 200))
                        files = sorted(directory.glob("*.json"),
                                       key=lambda p: p.stat().st_mtime, reverse=True)
                        for stale in files[keep:]:
                            stale.unlink()
                    except OSError:
                        pass
                except OSError:
                    snapshot_path = ""
        event = thread.emit_event(
            "prompt_built", rendered_sha256=sha, template_versions=versions,
            snapshot=snapshot_path, chars=len(rendered),
            section_names=[item["name"] for item in sections])
        try:
            setattr(thread, "_last_prompt_sha", sha)
        except Exception:
            pass
        return {"sha256": sha, "snapshot": snapshot_path, "versions": versions,
                "event": event.seq if event is not None else 0}

    def _budget_guard(self, thread) -> str:
        cfg = self.config
        if not any(cfg.get(key) for key in ("session_budget_usd", "daily_budget_usd", "agent_budgets")):
            return "ok"
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not home or not session_id:
            return "ok"
        from .costs import CostLedger
        ledger = CostLedger(home)
        agent = self._agent_name(thread)
        status = ledger.budget_status(session_id, cfg, agent)
        if status["action"] == "block":
            thread.emit_event("budget_exceeded", scope=status["exceeded_scope"],
                              spend=status["spend"], limits=status["limits"],
                              session_usd=status["session"].get("usd", 0.0))
            return "block"
        if status["action"] == "warn":
            scope = status["warning_scope"]
            warned = getattr(thread, "_budget_warned", None)
            if warned is None:
                warned = set()
                try:
                    setattr(thread, "_budget_warned", warned)
                except Exception:
                    pass
            if scope not in warned:
                warned.add(scope)
                thread.emit_event("budget_warning", scope=scope, spend=status["spend"],
                                  limits=status["limits"])
        return "ok"

    def _agent_name(self, thread) -> str:
        log = getattr(thread, "log", None)
        events = getattr(log, "events", None) or []
        if events and getattr(events[0], "type", "") == "session_created":
            value = events[0].data.get("agent") if isinstance(events[0].data, dict) else ""
            if value:
                return str(value)
        return str(self.config.get("agent") or "")

    def _record_cost(self, thread, response) -> dict | None:
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not home or not session_id:
            return None
        usage = getattr(response, "usage", None) or {}
        if not isinstance(usage, dict) or not usage:
            return None
        from .context_accounting import extract_usage
        norm = extract_usage(usage)
        if not (norm["prompt_tokens"] or norm["completion_tokens"] or norm["total_tokens"]):
            return None
        from .costs import CostLedger
        model = str(self.config.get("model") or getattr(self.provider, "model", "") or "")
        result = CostLedger(home).add(session_id, usage, model, self.config,
                                      self._agent_name(thread))
        cost = result["cost"]
        thread.emit_event(
            "cost_update", usd=cost["usd"], priced=bool(cost["priced"]), model=model,
            input_tokens=cost["input_tokens"], output_tokens=cost["output_tokens"],
            cache_read_tokens=cost["cache_read_tokens"],
            cache_write_tokens=cost["cache_write_tokens"],
            session_usd=result["session"].get("usd", 0.0),
            daily_usd=result["daily_usd"])
        return result

    def _housekeeping(self, thread) -> None:
        home = self._home()
        if home:
            session_id = getattr(thread, "session_id", None) or ""
            if session_id:
                try:
                    report = prune_tree(
                        pathlib.Path(home) / "artifacts" / session_id, keep_files=0,
                        max_age_seconds=float(self.config.get("artifact_retention_seconds", 0.0) or 0.0),
                        max_total_bytes=int(self.config.get("artifact_max_total_bytes", 0) or 0))
                    if report.get("removed"):
                        thread.emit_event("artifact_pruned", removed=report.get("removed", 0),
                                          freed_bytes=report.get("freed_bytes", 0))
                except Exception:
                    pass
            log = getattr(thread, "log", None)
            try:
                warn_bytes = int(self.config.get("session_log_warn_bytes", 0) or 0)
                path = getattr(log, "path", None)
                if warn_bytes > 0 and path is not None and pathlib.Path(path).is_file():
                    size = pathlib.Path(path).stat().st_size
                    if size > warn_bytes and not getattr(thread, "_session_log_large_warned", False):
                        setattr(thread, "_session_log_large_warned", True)
                        thread.emit_event("session_log_large", bytes=size, threshold=warn_bytes)
            except Exception:
                pass

    def _estimate_prompt_tokens(self, thread) -> int:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        prompt_text = self.prompt_builder.render(self.variables)
        schemas = None
        try:
            schemas = self.pipeline.registry.schemas(
                toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
        except Exception:
            schemas = None
        if self.config.get("context_meter_v2", False):
            try:
                measured = self._measure_meter(
                    history, prompt_text=prompt_text, tools=schemas,
                    session_id=getattr(thread, "session_id", None) or "")
                return int(measured.get("current_tokens") or 0)
            except Exception:
                pass
        try:
            from .context_meter import estimate_dict_tokens, estimate_text_tokens
            schema_tokens = estimate_dict_tokens(schemas) if schemas else 0
            return (estimate_tokens(history) + estimate_text_tokens(prompt_text)
                    + schema_tokens)
        except Exception:
            return estimate_tokens(history) + len(prompt_text) // 4

    def _measure_meter(self, history, *, prompt_text: str = "", tools=None,
                       session_id: str = "") -> dict:
        """Run ContextMeter (with incremental fold cache when configured)."""
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        model_name = str(self.config.get("model") or "")
        if self.config.get("context_meter_cache", True) and session_id and self._home():
            from .context_meter import IncrementalMeter
            cache_path = (pathlib.Path(self._home()) / "context_usage"
                          / f"{session_id}.meter.json")
            return IncrementalMeter(self.config).measure(
                history, cache_path=cache_path, prompt_text=prompt_text, tools=tools,
                provider=provider_name, model=model_name)
        meter = ContextMeter(self.config)
        return meter.measure(history, prompt_text=prompt_text, tools=tools,
                             provider=provider_name, model=model_name)

    def _measure_history_tokens(self, history, prompt_text: str = "",
                                tools=None, thread=None) -> int:
        if self.config.get("context_meter_v2", False):
            try:
                measured = self._measure_meter(
                    history, prompt_text=prompt_text, tools=tools,
                    session_id=(getattr(thread, "session_id", None) or "") if thread else "")
                return int(measured.get("current_tokens") or 0)
            except Exception:
                pass
        return estimate_tokens(history) + len(prompt_text or "") // 4

    def _route_budget(self) -> dict:
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        budget = resolve_compaction_budget(self.config, provider_name,
                                           str(self.config.get("model") or ""))
        if self.config.get("native_compaction") and getattr(
                self.provider, "supports_native_compaction", False):
            # Leave a safety margin so the provider-side native compaction fires
            # before the local trigger while local compaction stays armed.
            margin = _config_int(self.config.get("native_compaction_margin", 8192), 8192)
            if margin > 0:
                budget["threshold_tokens"] = max(32, int(budget.get("threshold_tokens") or 0) - margin)
        return budget

    def _current_tokens(self, thread) -> int:
        estimate = self._estimate_prompt_tokens(thread)
        if not self.config.get("dynamic_token_accounting", True):
            return estimate
        return self._tracker(thread).current_tokens(estimate)

    def _check_context_warning(self, thread) -> None:
        thresholds = self.config.get("context_warning_thresholds") or []
        if not thresholds:
            return
        window = int(self._route_budget().get("context_window") or 0)
        if window <= 0:
            return
        tokens = self._current_tokens(thread)
        ratio = tokens / window
        hit = getattr(thread, "_context_warning_hits", None)
        if hit is None:
            hit = set()
            try:
                setattr(thread, "_context_warning_hits", hit)
            except Exception:
                return
        for threshold in thresholds:
            try:
                value = float(threshold)
            except (TypeError, ValueError):
                continue
            if ratio >= value and value not in hit:
                hit.add(value)
                thread.emit_event("context_warning", threshold=value, ratio=round(ratio, 4),
                                  tokens=tokens, context_window=window)

    # -- compaction -------------------------------------------------------
    def _route_signature(self) -> str:
        provider_name = str(self.config.get("provider")
                            or type(self.provider).__name__)
        return f"{provider_name}/{self.config.get('model', '')}"

    def _maybe_model_switch_compact(self, thread):
        signature = self._route_signature()
        previous = getattr(thread, "_last_route_signature", None)
        try:
            setattr(thread, "_last_route_signature", signature)
        except Exception:
            pass
        if not self.config.get("model_switch_compaction", False):
            return None
        if not previous or previous == signature:
            return None
        log = getattr(thread, "log", None)
        if log is None or not log.messages():
            return None
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        budget = resolve_compaction_budget(self.config, provider_name,
                                           str(self.config.get("model") or ""))
        threshold = int(budget.get("threshold_tokens") or 0)
        if self._estimate_prompt_tokens(thread) < threshold:
            return None
        instructions = "model switch compaction for target route capacity"
        if self.config.get("handoff_on_model_switch", False):
            instructions = ("handoff to the target model: preserve goals, decisions, open "
                            "tasks, files/paths, anchors and next steps explicitly")
        return self.do_compact(
            thread, instructions=instructions,
            auto_reason="model_switch")

    def _archive_tool_output(self, thread, message) -> str:
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not home or not session_id:
            return ""
        base = pathlib.Path(home) / "artifacts" / session_id / "pruned"
        base.mkdir(parents=True, exist_ok=True)
        seq = getattr(message, "seq", None)
        name = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_"
                       for ch in str(getattr(message, "name", "tool") or "tool"))
        stem = f"{seq}" if seq is not None else f"x-{uuid.uuid4().hex[:8]}"
        path = base / f"{stem}-{name}.txt"
        try:
            content = str(getattr(message, "content", "") or "")
            path.write_text(content, encoding="utf-8")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            root = pathlib.Path(home) / "artifacts"
            try:
                index_archive(root, session_id, seq=seq, name=name,
                              path=path, chars=len(content))
            except OSError:
                pass
            try:
                prune_tree(pathlib.Path(home) / "artifacts" / session_id, keep_files=0,
                           max_age_seconds=float(self.config.get(
                               "artifact_retention_seconds", 0.0) or 0.0),
                           max_total_bytes=int(self.config.get(
                               "artifact_max_total_bytes", 0) or 0))
            except Exception:
                pass
            return str(path)
        except OSError:
            return ""

    def _has_compactable_range(self, thread) -> bool:
        """True when tail protection leaves an older range worth summarizing."""
        log = getattr(thread, "log", None)
        if log is None:
            return False
        history = log.messages()
        if not history:
            return False
        if self.config.get("context_engine") != "staged":
            return len(history) > 1
        policy = ContextPolicy.from_config(self.config)
        try:
            budget = self._route_budget()
            retain = max(64, int(budget.get("retain_tokens") or 0))
        except Exception:
            retain = policy.tail_budget_tokens()
        older, _tail = split_tail(history, retain, policy.min_tail_messages)
        if not older:
            return False
        return not all(m.content.startswith("[compaction summary]") for m in older)

    def _maybe_auto_compact(self, thread) -> bool:
        if getattr(thread, "_context_compaction_blocked", None):
            return False
        cooldown_until = self._thrash_cooldown_until(thread)
        if cooldown_until and time.time() < cooldown_until:
            return False
        budget = self._route_budget()
        threshold = int(budget.get("threshold_tokens") or 0)
        tokens = self._current_tokens(thread)
        if tokens >= threshold:
            # Tail protection may leave nothing to compact (e.g. a single long
            # first message). Skip silently instead of emitting a failed
            # compaction attempt on every step.
            if not self._has_compactable_range(thread):
                return False
            event = self.do_compact(thread, auto_reason="auto")
            return bool(event is not None and getattr(event, "type", "") == "compaction")
        return False

    def _maybe_idle_compact(self, thread, last_ts: str) -> bool:
        idle_seconds = float(self.config.get("idle_compaction_seconds") or 0)
        if idle_seconds <= 0 or self.config.get("context_engine") != "staged":
            return False
        previous = _parse_iso(last_ts)
        if previous is None:
            return False
        gap = (datetime.now(timezone.utc) - previous).total_seconds()
        if gap < idle_seconds:
            return False
        policy = ContextPolicy.from_config(self.config)
        window = int(self._route_budget().get("context_window") or 0)
        if window <= 0:
            return False
        tokens = self._current_tokens(thread)
        if tokens < window * max(0.05, min(policy.threshold, 0.5)):
            return False
        event = self.do_compact(thread, instructions="idle compaction before the next request",
                                auto_reason="idle")
        return bool(event is not None and getattr(event, "type", "") == "compaction")

    def _maybe_micro_compact(self, thread) -> bool:
        """Opt-in cheap pass: prune old tool results without summarizing.

        Changes the prompt prefix, so it stays disabled unless explicitly
        enabled via ``micro_compaction_enabled``.
        """
        if not self.config.get("micro_compaction_enabled", False):
            return False
        if self.config.get("context_engine") != "staged":
            return False
        window = int(self._route_budget().get("context_window") or 0)
        if window <= 0:
            return False
        threshold = _config_float(self.config.get("micro_compaction_threshold", 0.55), 0.55)
        tokens = self._current_tokens(thread)
        if tokens < window * max(0.05, min(threshold, 0.95)):
            return False
        policy = ContextPolicy.from_config(self.config)
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        if not history:
            return False
        session_id = getattr(thread, "session_id", None) or ""
        head_chars = max(80, int(policy.prune_head_chars or 120))
        pruned_history, pruned, archived = prune_tool_outputs_with_meta(
            history, min_chars=policy.prune_tool_min_chars,
            keep_recent=1, session_id=session_id,
            protect_skills=policy.protect_skill_outputs,
            head_chars=head_chars, tail_chars=policy.prune_tail_chars,
            archive=lambda message: self._archive_tool_output(thread, message))
        if pruned <= 0:
            return False
        replacements = []
        for old, new in zip(history, pruned_history):
            if old.content != new.content and getattr(old, "seq", None) is not None:
                replacements.append({"seq": old.seq, "content": new.content,
                                     "name": old.name or "tool"})
        if not replacements:
            return False
        thread.emit_event("tool_prune", replacements=replacements, trigger="micro_compaction",
                          pruned=len(replacements), archived=archived)
        thread.emit_event("micro_compaction", pruned=len(replacements),
                          tokens_before=tokens, tokens_after=self._current_tokens(thread))
        return True

    def _maybe_post_tool_prune(self, thread) -> bool:
        policy = ContextPolicy.from_config(self.config)
        window = int(self._route_budget().get("context_window") or 0)
        if window <= 0:
            return False
        tokens = self._current_tokens(thread)
        try:
            threshold = float(self.config.get("post_tool_prune_threshold",
                                               policy.post_tool_prune_threshold))
        except (TypeError, ValueError):
            threshold = policy.post_tool_prune_threshold
        if threshold <= 0:
            threshold = policy.threshold
        trigger = min(policy.threshold, threshold)
        if tokens < window * trigger:
            return False
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        if not history:
            return False
        session_id = getattr(thread, "session_id", None) or ""
        pruned_history, pruned, archived = prune_tool_outputs_with_meta(
            history, min_chars=policy.prune_tool_min_chars,
            keep_recent=policy.prune_keep_recent_tools, session_id=session_id,
            protect_skills=policy.protect_skill_outputs,
            head_chars=policy.prune_head_chars, tail_chars=policy.prune_tail_chars,
            cache_stable_prefix=policy.cache_stable_prefix,
            archive=lambda message: self._archive_tool_output(thread, message))
        if pruned <= 0:
            return False
        replacements = []
        for old, new in zip(history, pruned_history):
            if old.content != new.content and getattr(old, "seq", None) is not None:
                replacements.append({"seq": old.seq, "content": new.content,
                                     "name": old.name or "tool"})
        if not replacements:
            return False
        try:
            prompt_text = self.prompt_builder.render(self.variables)
        except Exception:
            prompt_text = ""
        tokens_after = self._measure_history_tokens(pruned_history, prompt_text, thread=thread)
        thread.emit_event("tool_prune", kind="post_tool", pruned=pruned,
                          replacements=replacements,
                          archived_tool_outputs=archived,
                          tokens_before=tokens, tokens_after=tokens_after)
        tracker = self._tracker(thread)
        tracker.reset_after_compaction(tokens_after)
        self._persist_usage(thread)
        try:
            setattr(thread, "_context_warning_hits", set())
        except Exception:
            pass
        return True

    def _merged_instructions(self, instructions: str) -> str:
        base = str(instructions or "").strip()
        configured = str(self.config.get("compact_instructions") or "").strip()
        if configured and configured not in base:
            return (base + "\n" if base else "") + configured
        return base

    def _summary_router(self, thread=None) -> SummaryRouter:
        routes = []
        source = self.compaction_provider
        if source is not None:
            if isinstance(source, (list, tuple)):
                routes.extend(p for p in source if p is not None)
            else:
                routes.append(source)
        elif (thread is not None and self.config.get("summary_use_answered_route", True)):
            answered = getattr(thread, "_answered_route_provider", None)
            if answered is not None:
                routes.append(answered)
        if (not routes) or self.config.get("summary_fallback_to_main", True):
            if not any(provider is self.provider for provider in routes):
                routes.append(self.provider)
        unique = []
        seen = set()
        for provider in routes:
            if id(provider) in seen:
                continue
            seen.add(id(provider))
            unique.append(provider)
        key = tuple(id(provider) for provider in unique)
        if (self._summary_router_obj is not None
                and getattr(self, "_summary_router_key", None) == key):
            return self._summary_router_obj
        self._summary_router_obj = SummaryRouter(
            unique,
            timeout_seconds=float(self.config.get("summary_timeout_seconds", 90.0) or 0.0),
            max_timeout_streak=int(self.config.get("summary_max_timeout_streak", 2) or 2),
            cooldown_seconds=float(self.config.get("summary_cooldown_seconds", 120.0) or 0.0))
        self._summary_router_key = key
        return self._summary_router_obj

    def _fail_compaction(self, thread, *, compaction_id: str, auto_reason: str,
                         trigger: str, code: str, message: str,
                         stage: str = "summary", remediation: str = ""):
        try:
            thread.emit_event("compaction/end", compaction_id=compaction_id,
                              trigger=trigger, error={"code": code, "message": message},
                              stage=stage)
        except Exception:
            pass
        try:
            setattr(thread, "_context_compaction_blocked", code)
        except Exception:
            pass
        return thread.emit_event("compaction_blocked", reason=code, message=message,
                                 auto_reason=auto_reason, trigger=trigger,
                                 compaction_id=compaction_id, stage=stage,
                                 remediation=remediation)

    def _thrash_cooldown_until(self, thread) -> float:
        until = float(getattr(thread, "_compaction_thrash_until", 0.0) or 0.0)
        if until:
            return until
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if home and session_id:
            path = pathlib.Path(home) / "context_cooldowns" / f"{session_id}.json"
            try:
                until = float(json.loads(path.read_text(encoding="utf-8")).get("until", 0.0))
            except Exception:
                until = 0.0
            if until:
                try:
                    setattr(thread, "_compaction_thrash_until", until)
                except Exception:
                    pass
        return until

    def _set_thrash_cooldown(self, thread) -> float:
        seconds = float(self.config.get("compaction_thrash_cooldown_seconds", 0.0) or 0.0)
        if seconds <= 0:
            return 0.0
        until = time.time() + seconds
        try:
            setattr(thread, "_compaction_thrash_until", until)
        except Exception:
            pass
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if home and session_id:
            try:
                path = pathlib.Path(home) / "context_cooldowns" / f"{session_id}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"until": until, "created_at": time.time()}),
                                encoding="utf-8")
                os.chmod(path, 0o600)
            except OSError:
                pass
        return until

    def _session_ledger(self, thread, history):
        ledger = getattr(thread, "_fact_ledger", None)
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if ledger is None and home and session_id:
            path = pathlib.Path(home) / "context_ledgers" / f"{session_id}.json"
            try:
                ledger = ContextFactLedger.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                ledger = None
                try:
                    if path.is_file():
                        path.replace(path.with_name(path.name + ".corrupt"))
                except Exception:
                    pass
        if ledger is None:
            ledger = ContextFactLedger()
        ledger.ingest(history)
        log = getattr(thread, "log", None)
        if log is not None and hasattr(log, "events"):
            try:
                ledger.prune_unverified(log.events)
            except Exception:
                pass
        try:
            setattr(thread, "_fact_ledger", ledger)
        except Exception:
            pass
        return ledger

    def _persist_ledger(self, thread, ledger) -> None:
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not (home and session_id and ledger is not None):
            return
        try:
            path = pathlib.Path(home) / "context_ledgers" / f"{session_id}.json"
            ledger.save_atomic(path)
        except Exception:
            pass
        self._sync_context_index(thread, ledger)

    def _sync_context_index(self, thread, ledger=None) -> None:
        """Best-effort refresh of the disposable SQLite context projection."""
        if not self.config.get("context_index_enabled", True):
            return
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        log = getattr(thread, "log", None)
        if not (home and session_id and log is not None):
            return
        try:
            from .context_index import ContextIndex
            with ContextIndex(home) as index:
                index.sync_session(session_id, log=log, ledger=ledger)
        except Exception:
            pass

    def do_compact(self, thread, instructions: str = "", force: bool = False,
                   auto_reason: str = "manual", cancel_event=None,
                   allow_degraded: bool = False):
        """Transactional wrapper around the compaction body.

        Any exception raised after ``compaction/start`` was written must close
        the transaction with ``compaction/end(error=...)`` so the session is
        never left permanently busy.
        """
        cancel_event = cancel_event if cancel_event is not None else getattr(
            thread, "_compaction_cancel_event", None)
        log = getattr(thread, "log", None)
        before_ids = set()
        if log is not None and hasattr(log, "active_compaction_start"):
            try:
                active = log.active_compaction_start()
                if active is not None:
                    before_ids.add(str(active.data.get("compaction_id")
                                       or f"seq-{active.seq}"))
            except Exception:
                pass
        try:
            return self._do_compact_inner(thread, instructions, force=force,
                                          auto_reason=auto_reason, cancel_event=cancel_event,
                                          allow_degraded=allow_degraded)
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"[:300]
            if log is not None and hasattr(log, "active_compaction_start"):
                try:
                    active = log.active_compaction_start()
                except Exception:
                    active = None
                if active is not None:
                    active_id = str(active.data.get("compaction_id") or f"seq-{active.seq}")
                    if active_id not in before_ids:
                        try:
                            thread.emit_event(
                                "compaction/end", compaction_id=active_id,
                                trigger="manual" if auto_reason == "manual" else auto_reason,
                                error={"code": "exception", "message": message,
                                       "stage": "commit"})
                        except Exception:
                            pass
                        try:
                            setattr(thread, "_context_compaction_blocked", "exception")
                        except Exception:
                            pass
                        try:
                            return thread.emit_event(
                                "compaction_blocked", reason="exception",
                                message=message, auto_reason=auto_reason,
                                compaction_id=active_id, stage="commit",
                                remediation="retry compaction; the session is no longer busy")
                        except Exception:
                            pass
            raise

    def _do_compact_inner(self, thread, instructions: str = "", force: bool = False,
                          auto_reason: str = "manual", cancel_event=None,
                          allow_degraded: bool = False):
        instructions = self._merged_instructions(instructions)
        session_id = getattr(thread, "session_id", None) or ""
        home = self._home()
        compaction_id = ""
        trigger = {"auto": "pressure", "overflow": "context_overflow",
                   "idle": "idle", "manual": "manual"}.get(auto_reason, auto_reason or "manual")
        lock = None
        if home and session_id:
            lock = CompressionLock(pathlib.Path(home) / "context_locks")
            stale_after = float(self.config.get("compression_lock_stale_seconds", 600.0) or 600.0)
            wait = float(self.config.get("compression_lock_wait_seconds", 0.0) or 0.0)
            if not lock.acquire(session_id, stale_after=stale_after, timeout=wait):
                return thread.emit_event("compaction_skipped", reason="locked",
                                         session_id=session_id, auto_reason=auto_reason,
                                         trigger=trigger)
        try:
            log = getattr(thread, "log", None)
            if log is not None and hasattr(log, "recover_orphan_compaction"):
                try:
                    log.recover_orphan_compaction()
                except Exception:
                    pass
            if log is not None and hasattr(log, "active_compaction_start"):
                active = log.active_compaction_start()
                if active is not None:
                    active_id = str(active.data.get("compaction_id") or "")
                    return thread.emit_event("compaction_skipped", reason="busy",
                                             active_compaction_id=active_id,
                                             auto_reason=auto_reason, trigger=trigger)

            if self.hooks is not None:
                self.hooks.run("pre_compact", {"session_id": thread.session_id})
            history = log.messages() if log is not None else []
            prev_compaction = next((event for event in reversed(log.events)
                                    if event.type == "compaction"), None) if log is not None else None
            prev_depth = int(prev_compaction.data.get("checkpoint_depth") or 0) if prev_compaction else 0
            prev_summary = str(prev_compaction.data.get("summary") or "") if prev_compaction else ""
            parent_summary_sha256 = (hashlib.sha256(prev_summary.encode("utf-8")).hexdigest()
                                     if prev_compaction else "")
            next_depth = prev_depth + 1
            max_depth = _config_int(self.config.get("max_summary_depth", 6), 6)
            rehydrate = bool(prev_compaction is not None and next_depth > max_depth
                             and log is not None and hasattr(log, "raw_messages"))
            staged = self.config.get("context_engine") == "staged"
            policy = ContextPolicy.from_config(self.config) if staged else None
            tail_override = None
            staged_tail_budget = None
            if staged and policy is not None:
                route_budget = self._route_budget()
                try:
                    policy.context_window = int(route_budget.get("context_window")
                                                or policy.context_window)
                except Exception:
                    pass
                if force:
                    before = estimate_tokens(history)
                    ratio = float(self.config.get("compact_force_tail_ratio", 0.3) or 0.3)
                    tail_override = max(32, int(before * ratio))
                retain_tokens = max(64, int(route_budget.get("retain_tokens") or 0))
                staged_tail_budget = (tail_override if tail_override is not None
                                      else retain_tokens)
                older, tail = split_tail(history, staged_tail_budget, policy.min_tail_messages)
                if rehydrate:
                    try:
                        raw_all = log.raw_messages()
                    except Exception:
                        raw_all = []
                    tail_seqs = {message.seq for message in tail
                                 if isinstance(getattr(message, "seq", None), int)}
                    min_tail = min(tail_seqs) if tail_seqs else None
                    raw_older = [message for message in raw_all
                                 if isinstance(getattr(message, "seq", None), int)
                                 and (min_tail is None or message.seq < min_tail)]
                    if raw_older:
                        history = raw_older + list(tail)
                        older, tail = split_tail(history, staged_tail_budget,
                                                 policy.min_tail_messages)
                if not older or all(message.content.startswith("[compaction summary]") for message in older):
                    # Routine auto/idle compaction with nothing compactable yet
                    # (tail protection kept every message) is a skip, not a
                    # failure and must not latch. Overflow/manual/force calls
                    # still fail closed because a reduction is required.
                    strict = bool(force) or auto_reason in ("overflow", "manual")
                    if strict:
                        try:
                            setattr(thread, "_context_compaction_blocked", "no_compactable_range")
                        except Exception:
                            pass
                    return thread.emit_event(
                        "compaction_blocked" if strict else "compaction_skipped",
                        reason="no_compactable_range",
                        message="no older history can be compacted safely",
                        auto_reason=auto_reason, trigger=trigger, stage="validate",
                        remediation="send more history or adjust context_tail_ratio/force")

            checkpoint = ""
            if (self.config.get("context_checkpoint_before_compress", True)
                    and home and session_id):
                checkpoint_dir = self.config.get("context_checkpoint_dir") or str(
                    pathlib.Path(home) / "context_checkpoints")
                store = ContextCheckpointStore(checkpoint_dir)
                try:
                    ckpt_path = store.save(
                        session_id, history, reason=auto_reason,
                        model=str(self.config.get("model") or ""),
                        tokens_before=estimate_tokens(history),
                        metadata={"instructions": instructions, "force": bool(force),
                                  "trigger": trigger},
                        redact=bool(self.config.get("context_checkpoint_redact", False)))
                    checkpoint = str(ckpt_path)
                    try:
                        store.prune(session_id, keep=int(
                            self.config.get("context_checkpoint_keep", 20) or 20),
                            max_age_seconds=float(self.config.get(
                                "context_checkpoint_max_age_seconds", 0.0) or 0.0),
                            max_total_bytes=int(self.config.get(
                                "context_checkpoint_max_bytes", 0) or 0))
                    except Exception:
                        pass
                except Exception as exc:
                    if self.config.get("context_checkpoint_required", False):
                        try:
                            setattr(thread, "_context_compaction_blocked", "checkpoint_failed")
                        except Exception:
                            pass
                        return thread.emit_event(
                            "compaction_failed", reason="checkpoint_failed",
                            error=f"{type(exc).__name__}: {exc}"[:300],
                            auto_reason=auto_reason, trigger=trigger)
                    checkpoint = ""

            base_generation = (log.surface_generation()
                               if log is not None and hasattr(log, "surface_generation") else 0)
            base_seq = log.events[-1].seq if log is not None and log.events else 0
            compaction_id = uuid.uuid4().hex
            register_compaction(compaction_id)
            start_event = thread.emit_event(
                "compaction/start", compaction_id=compaction_id, trigger=trigger,
                auto_reason=auto_reason, base_generation=base_generation,
                base_seq=base_seq,                    owner=owner_record(),
                checkpoint=checkpoint, engine="staged" if staged else "legacy",
                policy=policy.to_dict() if policy is not None else {},
                instructions=instructions)

            def surface_changed() -> bool:
                if log is None:
                    return False
                last_seq = log.events[-1].seq if log.events else 0
                gen = (log.surface_generation()
                       if hasattr(log, "surface_generation") else base_generation)
                return last_seq != start_event.seq or gen != base_generation

            if self.compaction_provider is not None:
                provider = self.compaction_provider
                summary_source = "explicit"
            elif (self.config.get("summary_use_answered_route", True)
                  and getattr(thread, "_answered_route_provider", None) is not None):
                provider = getattr(thread, "_answered_route_provider")
                summary_source = "answered_route"
            else:
                provider = self.provider
                summary_source = "main"
            if isinstance(provider, (list, tuple)):
                provider = provider[0] if provider else self.provider
            tracker = self._tracker(thread)
            tokens_source = tracker.source if self.config.get("dynamic_token_accounting", True) else "estimate"
            usage_store = self._usage_store()
            usage_file = f"{session_id}.json" if usage_store and session_id else ""
            degraded_allowed = bool(self.config.get("context_degraded_fallback", False)) or bool(allow_degraded)

            if staged:
                ledger = self._session_ledger(thread, history)
                try:
                    schemas = self.pipeline.registry.schemas(
                        toolsets=self.config.get("toolsets"),
                        denied=self.config.get("denied_tools"))
                except Exception:
                    schemas = []
                outcome = staged_compact(
                    history, provider=provider, policy=policy, instructions=instructions,
                    tail_override_tokens=tail_override, session_id=session_id,
                    router=self._summary_router(thread),
                    system_prompt=self.prompt_builder.render(self.variables),
                    tools=schemas,
                    cache_aligned_summary=bool(self.config.get("cache_aligned_summary", False)),
                    archive=lambda message: self._archive_tool_output(thread, message),
                    ledger=ledger,
                    tail_budget_tokens=staged_tail_budget,
                    cancel_event=cancel_event)
                summary = outcome.summary or ""
                error_code = ""
                error_message = ""
                error_stage = "summary"
                if getattr(outcome, "cancelled", False) or (
                        cancel_event is not None and cancel_event.is_set()):
                    return self._fail_compaction(
                        thread, compaction_id=compaction_id, auto_reason=auto_reason,
                        trigger=trigger, code="cancelled",
                        message="compaction cancelled by caller",
                        stage="summary", remediation="retry compaction when ready")
                if surface_changed():
                    error_code, error_stage = "changed", "commit"
                    error_message = "session surface changed while summarization was pending"
                elif not outcome.boundary or not summary:
                    error_code = "no_compactable_range"
                    error_message = "compaction produced no compactable range"
                elif outcome.summary_truncated:
                    error_code = "summary_truncated"
                    error_message = "summarization hit max tokens/content cap; incomplete checkpoint rejected"
                elif (policy.summary_schema_required and not outcome.summary_schema_ok):
                    error_code = "summary_invalid_schema"
                    error_message = "summary failed required schema/section validation"
                elif outcome.deterministic_fallback and not degraded_allowed:
                    error_code = "deterministic_fallback"
                    error_message = "summary model failed; deterministic digest requires context_degraded_fallback=true"
                elif outcome.tokens_after >= outcome.tokens_before:
                    error_code = "summary_not_smaller"
                    error_message = "framed summary is not smaller than the compacted range"

                degraded = bool(degraded_allowed and outcome.boundary and summary and (
                    outcome.summary_truncated or outcome.deterministic_fallback))
                degraded_reason = ""
                if degraded:
                    degraded_reason = ("summary_truncated" if outcome.summary_truncated
                                       else "deterministic_fallback")
                    if error_code in ("summary_truncated", "deterministic_fallback"):
                        error_code = ""
                        error_message = ""
                if error_code:
                    return self._fail_compaction(
                        thread, compaction_id=compaction_id, auto_reason=auto_reason,
                        trigger=trigger, code=error_code, message=error_message,
                        stage=error_stage,
                        remediation=("retry with a larger summary model, lower threshold, "
                                     "or enable context_degraded_fallback explicitly"
                                     if error_code in ("summary_truncated", "deterministic_fallback")
                                     else "reload session state or retry when idle"))

                reduction = (1.0 - (outcome.tokens_after / outcome.tokens_before)
                             if outcome.tokens_before else 0.0)
                min_reduction = float(self.config.get("compaction_min_reduction",
                                                      policy.min_reduction))
                thrashed = bool(outcome.boundary and outcome.tokens_before > 0
                                and reduction < min_reduction)
                self._last_compaction_thrashed = thrashed
                shadowed_seqs = [seq for seq in list(outcome.forgotten_seqs or [])
                                 if isinstance(seq, int)]
                shadowed_range = ({"start": shadowed_seqs[0], "end": shadowed_seqs[-1]}
                                  if shadowed_seqs else {})
                event = thread.emit_event(
                    "compaction", summary=summary, engine="staged",
                    tail=[message.to_dict() for message in outcome.tail],
                    summarized_messages=outcome.summarized_messages,
                    pruned_tool_results=outcome.pruned_tool_results,
                    tokens_before=outcome.tokens_before, tokens_after=outcome.tokens_after,
                    merged_previous=outcome.merged_previous, instructions=instructions,
                    forgotten_seqs=list(outcome.forgotten_seqs),
                    reduction=round(reduction, 4), thrashed=thrashed,
                    checkpoint=checkpoint, auto_reason=auto_reason, trigger=trigger,
                    summary_route_source=summary_source,
                    cache_alignment=bool(outcome.cache_alignment),
                    summary_tools_sent=bool(outcome.tools_sent),
                    summary_schema_ok=bool(outcome.summary_schema_ok),
                    summary_sanitized=bool(outcome.summary_sanitized),
                    summary_version=(sum(1 for e in (log.events if log is not None else [])
                                         if e.type == "compaction") + 1),
                    summary_parent_id=(next((str(e.data.get("compaction_id") or "")
                                             for e in reversed(log.events) if e.type == "compaction"),
                                            "") if log is not None else ""),
                    ledger_facts=len(ledger.all()) if ledger is not None else 0,
                    ledger_pinned=len(ledger.pinned()) if ledger is not None else 0,
                    ledger_verified=int(getattr(outcome, "ledger_verified", 0) or 0),
                    compaction_id=compaction_id, base_generation=base_generation,
                    surface_generation=base_generation + 1, base_seq=base_seq,
                    start_seq=start_event.seq, shadowed_seqs=shadowed_seqs,
                    shadowed_range=shadowed_range, degraded=degraded,
                    degraded_reason=degraded_reason,
                    finish_reason=outcome.summary_finish_reason,
                    summary_attempts=list(outcome.summary_attempts or []),
                    summary_route=outcome.summary_route,
                    summary_fallback=bool(outcome.summary_fallback),
                    summary_fallback_reason=outcome.summary_fallback_reason,
                    deterministic_fallback=bool(outcome.deterministic_fallback),
                    typed_input=bool(outcome.typed_input),
                    archived_tool_outputs=list(outcome.archived_tool_outputs or []),
                    tokens_source=tokens_source, usage_file=usage_file,
                    surface_op={"op": "replace", "start": start_event.seq, "end": base_seq,
                                "generation": base_generation + 1,
                                "mode": "rehydrate" if rehydrate else "compact"},
                    checkpoint_depth=next_depth,
                    parent_summary_sha256=parent_summary_sha256,
                    rehydrated=rehydrate,
                    anchor_total=int(getattr(outcome, "anchor_total", 0) or 0),
                    anchors_retained=int(getattr(outcome, "anchors_retained", 0) or 0))
                try:
                    thread.emit_event("compaction/end", compaction_id=compaction_id,
                                      trigger=trigger, error=None, committed_seq=event.seq)
                except Exception:
                    pass
                if thrashed:
                    thread.emit_event("compaction_thrashed", reason="insufficient_reduction",
                                      tokens_before=outcome.tokens_before,
                                      tokens_after=outcome.tokens_after,
                                      reduction=round(reduction, 4))
                self._persist_ledger(thread, ledger)
                reground_every = _config_int(self.config.get("ledger_reground_every", 4), 4)
                if (ledger is not None and reground_every > 0 and log is not None
                        and hasattr(log, "events")):
                    compaction_count = int(event.data.get("summary_version") or 0)
                    if compaction_count and compaction_count % reground_every == 0:
                        try:
                            report = ledger.reground(log.events)
                            self._persist_ledger(thread, ledger)
                            thread.emit_event("context_drift_report",
                                              compaction_id=compaction_id,
                                              compaction_count=compaction_count, **report)
                        except Exception:
                            pass
                if thrashed:
                    self._set_thrash_cooldown(thread)
                tracker.reset_after_compaction(outcome.tokens_after)
                self._persist_usage(thread)
                if hasattr(self.prompt_builder, "rebuild"):
                    try:
                        self.prompt_builder.rebuild()
                    except Exception:
                        pass
                if self.hooks is not None:
                    self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary,
                                                    "tokens_before": outcome.tokens_before,
                                                    "tokens_after": outcome.tokens_after})
                try:
                    setattr(thread, "_context_warning_hits", set())
                except Exception:
                    pass
                return event

            # Legacy non-staged compaction remains supported under the same transaction bracket.
            result = compact(history, provider=provider, keep_recent=1, instructions=instructions)
            if surface_changed():
                return self._fail_compaction(
                    thread, compaction_id=compaction_id, auto_reason=auto_reason,
                    trigger=trigger, code="changed",
                    message="session surface changed while summarization was pending",
                    stage="commit")
            summary = result.summary or "No prior context."
            legacy_projection = [Message(role="user", content="[compaction summary]\n" + summary)]
            legacy_projection.extend(result.kept or [])
            if estimate_tokens(legacy_projection) >= estimate_tokens(history):
                return self._fail_compaction(
                    thread, compaction_id=compaction_id, auto_reason=auto_reason,
                    trigger=trigger, code="summary_not_smaller",
                    message="legacy compaction did not reduce context size", stage="summary")
            shadowed_seqs = [message.seq for message in history
                             if getattr(message, "seq", None) is not None]
            shadowed_range = ({"start": shadowed_seqs[0], "end": shadowed_seqs[-1]}
                              if shadowed_seqs else {})
            event = thread.emit_event(
                "compaction", summary=summary,
                summarized_messages=result.summarized_messages,
                pruned_tool_results=result.pruned_tool_results,
                instructions=instructions, checkpoint=checkpoint,
                auto_reason=auto_reason, trigger=trigger, tokens_source=tokens_source,
                usage_file=usage_file, compaction_id=compaction_id,
                base_generation=base_generation, surface_generation=base_generation + 1,
                base_seq=base_seq, start_seq=start_event.seq,
                shadowed_seqs=shadowed_seqs, shadowed_range=shadowed_range,
                surface_op={"op": "replace", "start": start_event.seq, "end": base_seq,
                            "generation": base_generation + 1, "mode": "compact"},
                checkpoint_depth=next_depth,
                parent_summary_sha256=parent_summary_sha256,
                degraded=False, degraded_reason="")
            try:
                thread.emit_event("compaction/end", compaction_id=compaction_id,
                                  trigger=trigger, error=None, committed_seq=event.seq)
            except Exception:
                pass
            tracker.reset_after_compaction(0)
            self._persist_usage(thread)
            if hasattr(self.prompt_builder, "rebuild"):
                try:
                    self.prompt_builder.rebuild()
                except Exception:
                    pass
            if self.hooks is not None:
                self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary})
            try:
                setattr(thread, "_context_warning_hits", set())
            except Exception:
                pass
            return event
        finally:
            if compaction_id:
                unregister_compaction(compaction_id)
            if lock is not None:
                lock.release(session_id)
