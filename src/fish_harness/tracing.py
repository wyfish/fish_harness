"""Lightweight W3C-style trace identifiers for turns, tools and subagents."""
from __future__ import annotations

import os
import secrets


def new_trace_id() -> str:
    return secrets.token_hex(16)


def new_span_id() -> str:
    return secrets.token_hex(8)


def current_trace_env() -> str:
    return os.environ.get("FISH_TRACE_ID", "").strip()
