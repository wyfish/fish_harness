"""Small static model catalog + conservative fallback limits."""
from __future__ import annotations

CATALOG = {
    ("deepseek", "deepseek-flash"): {"context_window": 128000, "max_output_tokens": 8192},
    ("deepseek", "deepseek-chat"): {"context_window": 128000, "max_output_tokens": 8192},
    ("deepseek", "deepseek-reasoner"): {"context_window": 128000, "max_output_tokens": 32768},
    ("anthropic", "claude-sonnet"): {"context_window": 200000, "max_output_tokens": 8192},
    ("openai", "gpt-4.1"): {"context_window": 1047576, "max_output_tokens": 32768},
    ("openai", "gpt-4o"): {"context_window": 128000, "max_output_tokens": 16384},
}


def resolve_model_limits(provider: str = "", model: str = "",
                         override_window: int | None = None,
                         override_output: int | None = None,
                         default_window: int = 128000) -> dict:
    provider_key = str(provider or "").lower()
    model_key = str(model or "").lower()
    row = CATALOG.get((provider_key, model_key))
    if row is None:
        # Match by model suffix/prefix if provider omitted.
        for (cat_provider, cat_model), value in CATALOG.items():
            if model_key and (model_key == cat_model or model_key.startswith(cat_model)):
                row = value
                break
    row = dict(row or {})
    window = int(override_window or row.get("context_window") or default_window)
    max_output = int(override_output or row.get("max_output_tokens") or 0)
    return {"provider": provider_key, "model": model_key,
            "context_window": max(1, window), "max_output_tokens": max(0, max_output),
            "known": bool(row), "suggested_headroom": int(window * 0.5)}
