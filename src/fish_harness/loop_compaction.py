"""Staged compaction/summary helpers mixin for AgentLoop."""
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


class LoopCompactionMixin:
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            setattr(thread, "_context_compaction_blocked", code)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                until = 0.0
            if until:
                try:
                    setattr(thread, "_compaction_thrash_until", until)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
        return until


    def _set_thrash_cooldown(self, thread) -> float:
        seconds = float(self.config.get("compaction_thrash_cooldown_seconds", 0.0) or 0.0)
        if seconds <= 0:
            return 0.0
        until = time.time() + seconds
        try:
            setattr(thread, "_compaction_thrash_until", until)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            return self._do_compact_inner(thread, instructions, force=force,
                                          auto_reason=auto_reason, cancel_event=cancel_event,
                                          allow_degraded=allow_degraded)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            message = f"{type(exc).__name__}: {exc}"[:300]
            if log is not None and hasattr(log, "active_compaction_start"):
                try:
                    active = log.active_compaction_start()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            pass
                        try:
                            setattr(thread, "_context_compaction_blocked", "exception")
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            pass
                        try:
                            return thread.emit_event(
                                "compaction_blocked", reason="exception",
                                message=message, auto_reason=auto_reason,
                                compaction_id=active_id, stage="commit",
                                remediation="retry compaction; the session is no longer busy")
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                except (TypeError, ValueError, OverflowError, OSError):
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
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                    if self.config.get("context_checkpoint_required", False):
                        try:
                            setattr(thread, "_context_compaction_blocked", "checkpoint_failed")
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            pass
                if thrashed:
                    self._set_thrash_cooldown(thread)
                tracker.reset_after_compaction(outcome.tokens_after)
                self._persist_usage(thread)
                if hasattr(self.prompt_builder, "rebuild"):
                    try:
                        self.prompt_builder.rebuild()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                if self.hooks is not None:
                    self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary,
                                                    "tokens_before": outcome.tokens_before,
                                                    "tokens_after": outcome.tokens_after})
                try:
                    setattr(thread, "_context_warning_hits", set())
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            tracker.reset_after_compaction(0)
            self._persist_usage(thread)
            if hasattr(self.prompt_builder, "rebuild"):
                try:
                    self.prompt_builder.rebuild()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            if self.hooks is not None:
                self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary})
            try:
                setattr(thread, "_context_warning_hits", set())
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            return event
        finally:
            if compaction_id:
                unregister_compaction(compaction_id)
            if lock is not None:
                lock.release(session_id)
