#!/usr/bin/env python3
"""Context Compaction — dynamic trigger for context-window pressure.

Part of Hermes multi-agent pipeline (P1b). Monitors cumulative context
size across skill definitions, plan artifacts, and conversation history.
When the estimated token count exceeds a configurable threshold (default
80% of the model's context window), triggers compaction via the compact
lane context template or a lossless on-disk archive of older messages.
This is a local pack utility, not Hermes native runtime compression.

Usage:
  # Estimate current context tokens
  python3 context_compactor.py estimate --history-file .hermes/state/messages.jsonl

  # Check if compaction is needed
  python3 context_compactor.py check --history-file .hermes/state/messages.jsonl

  # Compact older messages (keep last N)
  python3 context_compactor.py compact --history-file .hermes/state/messages.jsonl --keep-last 10

  # Compact with model-specific context window
  python3 context_compactor.py estimate --model claude-sonnet-4 --history-file ...
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import os
import hashlib
import uuid
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

# ─── Model context windows (default, tokens) ──────────────────────────────────

MODEL_WINDOWS: dict[str, int] = {
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4.5": 256_000,
    "gpt-5.5": 256_000,
    "claude-sonnet-4": 200_000,
    "claude-opus-4": 200_000,
    "claude-haiku-3.5": 200_000,
    "gemini-2.5-pro": 1_048_576,
    "gemini-2.5-flash": 1_048_576,
    "deepseek-v4": 128_000,
    "deepseek-v4-pro": 128_000,
    "default": 128_000,
}

DEFAULT_THRESHOLD_FRACTION = 0.80  # 80% of model context window
DEFAULT_LOG_DIR = ".hermes/state/daily"
APPROX_CHARS_PER_TOKEN = 3.5  # rough heuristic: ~3.5 chars per token for code+English

# ─── Token estimation ─────────────────────────────────────────────────────────


def _chars_to_tokens(chars: int) -> int:
    """Rough token count from character count."""
    return max(1, int(chars / APPROX_CHARS_PER_TOKEN))


def estimate_context_tokens(
    skill_ctx: str = "",
    plan_ctx: str = "",
    history_ctx: str = "",
) -> int:
    """Estimate total token count from three context sources.

    Args:
        skill_ctx: Raw text of loaded skill definitions (SKILL.md files).
        plan_ctx: Raw text of plan.json and task-plan artifacts.
        history_ctx: Raw text of conversation history or messages JSONL.

    Returns:
        Estimated token count (integer).
    """
    total_chars = len(skill_ctx) + len(plan_ctx) + len(history_ctx)
    return _chars_to_tokens(total_chars)


def should_compact(
    token_count: int,
    threshold: int | None = None,
    model: str = "default",
    threshold_fraction: float = DEFAULT_THRESHOLD_FRACTION,
) -> bool:
    """Determine if compaction should be triggered.

    Args:
        token_count: Current estimated token count.
        threshold: Explicit token threshold. If None, calculated from model
                   window * threshold_fraction.
        model: Model name key from MODEL_WINDOWS.
        threshold_fraction: Fraction of context window (default 0.80).

    Returns:
        True if token_count exceeds the threshold.
    """
    if threshold is not None:
        return token_count > threshold

    window = MODEL_WINDOWS.get(model, MODEL_WINDOWS["default"])
    return token_count > int(window * threshold_fraction)


def _validate_messages(messages: Any) -> None:
    if not isinstance(messages, list):
        raise TypeError("history must be a list of messages")
    for message in messages:
        if not isinstance(message, dict) or not isinstance(message.get("role"), str) or "content" not in message:
            raise ValueError("each message needs a string role and content")
    # Reject non-JSON data rather than losing opaque tool/content fields.
    json.dumps(messages, ensure_ascii=False, allow_nan=False)


def _read_archive(note: dict[str, Any]) -> dict[str, Any]:
    try:
        raw = Path(note["archive_path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != note["archive_sha256"]:
            raise ValueError("archive content hash mismatch")
        payload = json.loads(raw)
        if payload.get("schema_version") != 1:
            raise ValueError("unsupported archive schema")
        _validate_messages(payload["messages"])
        _validate_messages(payload["archived_messages"])
        return payload
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("compaction archive unavailable or invalid") from exc


def restore_context(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Restore all archived messages, retaining current tail; never infer truth."""
    _validate_messages(messages)
    restored = []
    for message in messages:
        if message.get("compacted"):
            if message.get("compaction_schema") != 1:
                raise ValueError("legacy lossy placeholder cannot restore original truth")
            restored.extend(_read_archive(message)["archived_messages"])
        else:
            restored.append(message)
    return restored


def _persist_archive(path: Path, raw: bytes) -> None:
    """Exclusive immutable file, private permissions, fsync + exact readback."""
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        if path.read_bytes() != raw:
            raise OSError("archive readback mismatch")
    except Exception:
        if created:
            path.unlink(missing_ok=True)
        raise


def compact_context(
    messages: list[dict[str, Any]],
    keep_last_n: int,
    summarizer_note: bool = True,
    *,
    archive_path: str | Path | None = None,
    canonical_state: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Archive before compaction; old positional API stays lossless by default.

    No destination, disabled note, or unsafe persistence returns original history.
    Caller supplies canonical state verbatim, never an LLM-derived approximation.
    Older archives are flattened into this immutable archive for repeated rounds.
    """
    _validate_messages(messages)
    if type(keep_last_n) is not int or keep_last_n < 0:
        raise ValueError("keep_last_n must be a nonnegative integer")
    if canonical_state is not None and not isinstance(canonical_state, dict):
        raise TypeError("canonical_state must be a dict")
    if len(messages) <= keep_last_n or archive_path is None or not summarizer_note:
        return list(messages)
    keep = messages[-keep_last_n:] if keep_last_n else []
    older = messages[:-keep_last_n] if keep_last_n else messages
    try:
        originals = restore_context(older)
        state_history = []
        for message in older:
            if message.get("compacted"):
                previous = _read_archive(message)
                state_history.extend(previous.get("state_history", []))
                if previous.get("canonical_state") is not None:
                    state_history.append(previous["canonical_state"])
        state = canonical_state
        if state is None and state_history:
            state = state_history[-1]
        payload = {"schema_version": 1, "messages": restore_context(messages),
                   "archived_messages": originals, "input_messages": messages,
                   "canonical_state": state, "state_history": state_history}
        raw = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")
        path = Path(archive_path).absolute()
        _persist_archive(path, raw)
    except (OSError, ValueError, TypeError):
        return list(messages)
    note = {"role": "system", "content": (
        "[PACK CONTEXT ARCHIVED] Earlier history is preserved verbatim in "
        f"{path}. Read the hash-checked archive/restore_context before resolving "
        "authority, candidate, FAIL, blockers or next gate; this note is not approval. "
        "Supplied canonical state (opaque, not independently validated): "
        + json.dumps(state, ensure_ascii=False)),
        "compacted": True, "compaction_schema": 1,
        "compacted_count": len(originals), "canonical_state": state,
        "archive_path": str(path), "archive_sha256": hashlib.sha256(raw).hexdigest()}
    return [note] + keep


def _load_messages_from_jsonl(path: str) -> list[dict[str, Any]]:
    """Accept JSON arrays (including our output) or strict JSONL; fail closed."""
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        messages = json.loads(text)
    else:
        messages = [json.loads(line) for line in text.splitlines() if line.strip()]
    _validate_messages(messages)
    return messages


def _load_text_from_file(path: str) -> str:
    """Load entire text content from a file path, or return empty string."""
    p = Path(path)
    if not p.exists():
        return ""
    try:
        return p.read_text()
    except (OSError, UnicodeDecodeError):
        return ""


def _log_compaction_event(
    token_count: int,
    threshold: int,
    model: str,
    compacted_count: int,
    log_dir: str = DEFAULT_LOG_DIR,
) -> None:
    """Write a compaction event to the daily log (same format as daily_log.py)."""
    path = Path(log_dir) / f"{datetime.now(timezone.utc).date().isoformat()}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": "context_compaction",
        "token_count": token_count,
        "threshold": threshold,
        "model": model,
        "compacted_count": compacted_count,
    }
    with open(path, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ─── CLI ──────────────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Context Compaction — dynamic context-window trigger"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # estimate
    p_est = sub.add_parser("estimate", help="Estimate total context tokens")
    p_est.add_argument("--skill-file", help="Path to cumulated skill context (text file)")
    p_est.add_argument("--plan-file", default=".hermes/state/plan.json", help="Path to plan.json")
    p_est.add_argument("--history-file", help="Path to messages JSONL (conversation history)")
    p_est.add_argument("--model", default="default", help="Model name for context window reference")
    p_est.add_argument("--threshold-fraction", type=float, default=DEFAULT_THRESHOLD_FRACTION)

    # check
    p_chk = sub.add_parser("check", help="Check if compaction is needed")
    p_chk.add_argument("--skill-file", help="Path to cumulated skill context")
    p_chk.add_argument("--plan-file", default=".hermes/state/plan.json")
    p_chk.add_argument("--history-file", help="Path to messages JSONL")
    p_chk.add_argument("--model", default="default")
    p_chk.add_argument("--threshold-fraction", type=float, default=DEFAULT_THRESHOLD_FRACTION)
    p_chk.add_argument("--threshold", type=int, help="Explicit token threshold (overrides model)")
    p_chk.add_argument("--log", action="store_true", help="Log compaction event to daily log")

    # compact
    p_cmp = sub.add_parser("compact", help="Compact message history")
    p_cmp.add_argument("--history-file", required=True, help="Path to messages JSONL")
    p_cmp.add_argument("--keep-last", type=int, default=10, help="Messages to keep verbatim")
    p_cmp.add_argument("--output", help="Output file (default: stdout JSON)")
    p_cmp.add_argument("--no-note", action="store_true", help="Return lossless history without archive note")
    p_cmp.add_argument("--archive-file", help="New immutable archive (default: unique file beside history)")
    p_cmp.add_argument("--canonical-state-file", help="Canonical state JSON object, preserved verbatim")

    args = parser.parse_args()

    if args.cmd == "estimate":
        skill = _load_text_from_file(args.skill_file) if args.skill_file else ""
        plan = _load_text_from_file(args.plan_file)
        history = _load_text_from_file(args.history_file) if args.history_file else ""

        tokens = estimate_context_tokens(skill, plan, history)
        window = MODEL_WINDOWS.get(args.model, MODEL_WINDOWS["default"])
        threshold = int(window * args.threshold_fraction)

        result = {
            "estimated_tokens": tokens,
            "model": args.model,
            "context_window": window,
            "context_window_source": "static_estimate" if args.model in MODEL_WINDOWS else "fallback_estimate",
            "effective_context_window_verified": False,
            "threshold": threshold,
            "usage_pct": round(tokens / window * 100, 1),
            "needs_compaction": tokens > threshold,
            "breakdown": {
                "skill_ctx_chars": len(skill),
                "skill_ctx_tokens": _chars_to_tokens(len(skill)),
                "plan_ctx_chars": len(plan),
                "plan_ctx_tokens": _chars_to_tokens(len(plan)),
                "history_ctx_chars": len(history),
                "history_ctx_tokens": _chars_to_tokens(len(history)),
            },
        }
        print(json.dumps(result, indent=2))
        sys.exit(0 if not result["needs_compaction"] else 1)

    elif args.cmd == "check":
        skill = _load_text_from_file(args.skill_file) if args.skill_file else ""
        plan = _load_text_from_file(args.plan_file)
        history = _load_text_from_file(args.history_file) if args.history_file else ""

        tokens = estimate_context_tokens(skill, plan, history)

        needs = should_compact(
            tokens,
            threshold=args.threshold,
            model=args.model,
            threshold_fraction=args.threshold_fraction,
        )

        window = MODEL_WINDOWS.get(args.model, MODEL_WINDOWS["default"])
        threshold_val = args.threshold or int(window * args.threshold_fraction)

        result = {
            "estimated_tokens": tokens,
            "model": args.model,
            "context_window": window,
            "context_window_source": "static_estimate" if args.model in MODEL_WINDOWS else "fallback_estimate",
            "effective_context_window_verified": False,
            "threshold": threshold_val,
            "usage_pct": round(tokens / window * 100, 1),
            "needs_compaction": needs,
            "recommendation": (
                "Switch to compact-lane-context.md or run 'compact' subcommand"
                if needs
                else "Context within threshold — no compaction needed"
            ),
        }
        print(json.dumps(result, indent=2))

        if needs and args.log:
            _log_compaction_event(
                tokens, threshold_val, args.model,
                compacted_count=0,  # check doesn't compact, just records need
            )

        sys.exit(1 if needs else 0)

    elif args.cmd == "compact":
        try:
            messages = _load_messages_from_jsonl(args.history_file)
            state = json.loads(Path(args.canonical_state_file).read_text(encoding="utf-8")) if args.canonical_state_file else None
            archive = args.archive_file or str(Path(args.history_file).absolute().parent / "compaction" / f"{uuid.uuid4().hex}.json")
            if args.output:
                output_path = Path(args.output).resolve()
                protected = [Path(archive).resolve()]
                protected.extend(Path(m["archive_path"]).resolve() for m in messages if m.get("compacted") and "archive_path" in m)
                if output_path in protected:
                    raise ValueError("output must not overwrite a compaction archive")
            compacted = compact_context(
                messages,
                keep_last_n=args.keep_last,
                summarizer_note=not args.no_note,
                archive_path=archive,
                canonical_state=state,
            )
        except (OSError, ValueError, TypeError) as exc:
            parser.error(str(exc))

        output = json.dumps(compacted, indent=2, ensure_ascii=False)
        if args.output:
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(output + "\n")
            print(f"History {len(messages)} → {len(compacted)} messages (lossless fallback possible) → {args.output}")
        else:
            print(output)


if __name__ == "__main__":
    main()
