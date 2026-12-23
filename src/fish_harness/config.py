"""Layered configuration: defaults -> bundles -> home -> profile -> project -> env.

Mirrors DeepSeek Harness' profile/bundle layering and Hermes' per-profile home
isolation, using plain JSON so the platform stays dependency-free.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import re
from typing import Any

DEFAULTS: dict[str, Any] = {
    "model": "mock-model",
    "provider": "mock",
    "show_reasoning": False,
    "context_window": 128000,
    "auto_compact_threshold": 0.8,
    "permission_mode": "workspace-write",
    "approval_policy": "on-request",
    "max_spawn_depth": 3,
    "max_output_chars": 12000,
    "max_parallel_subagents": 8,
    "bundles": ["core"],
    "hooks": [],
    "rules": [],
    "mcp_servers": {},
    "provider_config": {},
    "providers": {},
    "fallback_providers": [],
    "plugins": {"enabled": [], "disabled": []},
    "skills": {"external_dirs": []},
    "gateway": {"allow_all_users": False, "platforms": {}},
    "memory_budgets": {"memory": 2200, "user": 1375},
    "context_engine": "staged",
    "context_tail_ratio": 0.25,
    "prune_tool_min_chars": 400,
    "prune_keep_recent_tools": 2,
    "max_summary_chars": 6000,
    "max_input_chars": 24000,
    "max_compactions_per_turn": 1,
    "curator": {"stale_after_days": 14, "archive_after_days": 30, "interval_hours": 168},
    "compaction_min_reduction": 0.10,
    "compact_instructions": "",
    "compact_force_tail_ratio": 0.3,
    "overflow_recovery_retries": 1,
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
    "context_checkpoint_keep": 20,
    "compression_lock_stale_seconds": 600.0,
    "dynamic_token_accounting": True,
    "model_switch_compaction": False,
    "route_policies": [],
    "context_meter_v2": True,
    "use_model_catalog": False,
    "cache_aligned_summary": False,
    "summary_schema_required": False,
    "summary_required_sections": [],
    "summary_use_answered_route": True,
    "prune_head_chars": 0,
    "prune_tail_chars": 0,
    "cache_stable_prefix": 0,
    "compaction_thrash_cooldown_seconds": 60.0,
    "compression_lock_wait_seconds": 0.0,
    "context_checkpoint_redact": False,
    "context_checkpoint_max_age_seconds": 2592000.0,
    "context_checkpoint_max_bytes": 0,
    "artifact_retention_seconds": 2592000.0,
    "artifact_max_total_bytes": 524288000,
    "section_budgets": {},
    "sections_total_budget_chars": 0,
    "image_tokens_default": 765,
    "context_image_offload": True,
    "context_image_blocks": True,
    "provider_supports_images": False,
    "provider_max_images": 0,
    "provider_max_retries": 2,
    "provider_retry_backoff": 0.5,
    "prompt_cache": False,
    "prompt_cache_key": "",
    "provider_proxy": "",
    "thinking_budget_tokens": 0,
    "max_tokens": 0,
    "fallback_failure_threshold": 3,
    "fallback_cooldown_seconds": 30.0,
    "fallback_max_errors": 100,
    "model_pricing": {},
    "session_budget_usd": 0.0,
    "daily_budget_usd": 0.0,
    "agent_budgets": {},
    "cost_warn_ratio": 0.8,
    "session_log_warn_bytes": 67108864,
    "prompt_snapshot_enabled": True,
    "prompt_snapshot_max_files": 200,
    "connector_endpoints": {},
    "connector_write_enabled": False,
    "include_git_status": True,
    "memory_refresh_on_compact": True,
    "memory_refresh_policy": "compact",
    "model_context_windows": {},
    "effective_context_window": 0,
    "context_warning_thresholds": [0.7, 0.9],
    "repo_map_tokens": 400,
    "spill_tool_outputs": True,
    "artifact_threshold_chars": 8000,
    "artifact_head_chars": 1500,
    "context_references": True,
    "context_reference_max_chars": 20000,
    "context_reference_total_chars": 60000,
    "max_steps": 50,
    "toolsets": None,
    "denied_tools": None,
    "max_summary_depth": 6,
    "ledger_reground_every": 4,
    "micro_compaction_enabled": False,
    "micro_compaction_threshold": 0.55,
    "handoff_on_model_switch": False,
    "native_compaction_margin": 8192,
    "context_index_enabled": True,
    "context_meter_cache": True,
}

ENV_MAP = {
    "FISH_MODEL": "model",
    "FISH_PROVIDER": "provider",
    "FISH_PERMISSION_MODE": "permission_mode",
    "FISH_APPROVAL_POLICY": "approval_policy",
    "FISH_CONTEXT_WINDOW": "context_window",
}


def fish_home(env: dict | None = None) -> str:
    environ = os.environ if env is None else env
    override = environ.get("FISH_HARNESS_HOME")
    if override:
        return override
    return str(pathlib.Path.home() / ".fish_harness")


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _read_json(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _apply_env(cfg: dict, env: dict) -> dict:
    for env_key, cfg_key in ENV_MAP.items():
        if env.get(env_key):
            cfg[cfg_key] = env[env_key]
    if env.get("FISH_CONTEXT_WINDOW") and str(cfg.get("context_window", "")).isdigit():
        cfg["context_window"] = int(cfg["context_window"])
    return cfg


def load_config(project_root: str | os.PathLike = ".", profile: str | None = None,
                home: str | os.PathLike | None = None, env: dict | None = None) -> dict:
    """Resolve effective config.

    Order (later wins): DEFAULTS -> home bundles -> home config.json ->
    profile config -> project bundles -> project .fish_harness/config.json ->
    environment overrides.
    """
    environ = os.environ if env is None else env
    home_path = pathlib.Path(home or fish_home(environ))
    project = pathlib.Path(project_root)

    from . import settings as _settings

    cfg = copy.deepcopy(DEFAULTS)

    home_cfg = _settings.expand_env(_read_json(home_path / "config.json"), environ)
    for bundle in list(DEFAULTS["bundles"]) + list(home_cfg.get("bundles", [])):
        cfg = _deep_merge(cfg, _settings.expand_env(_read_json(home_path / "bundles" / f"{bundle}.json"), environ))
    cfg = _deep_merge(cfg, home_cfg)

    if profile and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(profile)):
        profile_cfg = _read_json(home_path / "profiles" / f"{profile}.json")
        cfg = _deep_merge(cfg, profile_cfg)
        cfg["profile"] = profile

    project_cfg = _settings.expand_env(_read_json(project / ".fish_harness" / "config.json"), environ)
    if project_cfg:
        # Untrusted project config must not be able to widen its own trust or
        # redirect stored connector credentials to another host.
        from .trust import is_project_trusted
        if not is_project_trusted(home_path, project):
            for _untrusted_key in ("connector_endpoints", "connector_write_enabled",
                                   "trust_project_hooks", "trust_project_plugins"):
                project_cfg.pop(_untrusted_key, None)
    for bundle in project_cfg.get("bundles", []):
        cfg = _deep_merge(cfg, _settings.expand_env(_read_json(project / ".fish_harness" / "bundles" / f"{bundle}.json"), environ))
    cfg = _deep_merge(cfg, project_cfg)

    cfg = _apply_env(cfg, environ)
    cfg.setdefault("home", str(home_path))
    cfg.setdefault("project_root", str(project))
    return cfg
