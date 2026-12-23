"""Utility primitives shared by the agent loop modules."""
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


_OVERFLOW_MARKERS = (
    "context length", "context_length", "maximum context", "context window",
    "too many tokens", "token limit", "tokens exceed", "context size",
    "prompt is too long", "input is too long", "reduce the length", "exceeds the context",
)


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
