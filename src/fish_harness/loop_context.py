"""Archive/prune/auto-compaction helpers mixin for AgentLoop."""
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


class LoopContextMixin:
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
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return True


    def _session_ledger(self, thread, history):
        ledger = getattr(thread, "_fact_ledger", None)
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if ledger is None and home and session_id:
            path = pathlib.Path(home) / "context_ledgers" / f"{session_id}.json"
            try:
                ledger = ContextFactLedger.from_dict(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                ledger = None
                try:
                    if path.is_file():
                        path.replace(path.with_name(path.name + ".corrupt"))
                except (OSError, ValueError, TypeError, KeyError, AttributeError):
                    pass
        if ledger is None:
            ledger = ContextFactLedger()
        ledger.ingest(history)
        log = getattr(thread, "log", None)
        if log is not None and hasattr(log, "events"):
            try:
                ledger.prune_unverified(log.events)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            setattr(thread, "_fact_ledger", ledger)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
