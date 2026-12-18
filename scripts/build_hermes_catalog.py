#!/usr/bin/env python3
"""Build the bundled Hermes provider/model catalog (gzip JSON).

Inputs (read-only, local Hermes install):
  ~/.hermes/models_dev_cache.json      models.dev provider + model metadata cache
  ~/.hermes/hermes-agent/hermes_cli/providers.py  HERMES_OVERLAYS (hardcoded below,
      mirroring that file; regenerated with --overlays-from to refresh)

Output:
  src/fish_harness/data/hermes_catalog.json.gz

Model fields are compacted to what the fish_harness desktop picker needs:
name / context / output / tool_call / reasoning / attachment.
"""
from __future__ import annotations

import argparse
import gzip
import json
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CACHE = pathlib.Path.home() / ".hermes" / "models_dev_cache.json"
OUTPUT = ROOT / "src" / "fish_harness" / "data" / "hermes_catalog.json.gz"

# Mirror of hermes_cli/providers.py HERMES_OVERLAYS (fields we need).
OVERLAYS = {
    "moa": {"transport": "openai_chat", "auth_type": "virtual", "api": "moa://local"},
    "openrouter": {"is_aggregator": True, "base_url_env_var": "OPENROUTER_BASE_URL"},
    "nous": {"auth_type": "oauth_device_code", "api": "https://inference-api.nousresearch.com/v1",
             "name": "Nous Portal"},
    "openai-codex": {"transport": "codex_responses", "auth_type": "oauth_external",
                     "api": "https://chatgpt.com/backend-api/codex", "name": "OpenAI Codex (ChatGPT)"},
    "openai-api": {"transport": "codex_responses", "api": "https://api.openai.com/v1",
                   "base_url_env_var": "OPENAI_BASE_URL", "name": "OpenAI API"},
    "xai-oauth": {"transport": "codex_responses", "auth_type": "oauth_external",
                  "api": "https://api.x.ai/v1", "base_url_env_var": "XAI_BASE_URL"},
    "qwen-oauth": {"auth_type": "oauth_external", "api": "https://portal.qwen.ai/v1",
                   "base_url_env_var": "HERMES_QWEN_BASE_URL", "name": "Qwen OAuth"},
    "lmstudio": {"api": "http://127.0.0.1:1234/v1", "base_url_env_var": "LM_BASE_URL",
                 "extra_env_vars": ("LM_API_KEY",), "auth_type": "api_key"},
    "anthropic": {"transport": "anthropic_messages", "extra_env_vars": ("ANTHROPIC_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")},
    "zai": {"extra_env_vars": ("GLM_API_KEY", "ZAI_API_KEY", "Z_AI_API_KEY"), "base_url_env_var": "GLM_BASE_URL"},
    "kimi-for-coding": {"base_url_env_var": "KIMI_BASE_URL"},
    "stepfun": {"extra_env_vars": ("STEPFUN_API_KEY",), "api": "https://api.stepfun.ai/step_plan/v1",
                "base_url_env_var": "STEPFUN_BASE_URL"},
    "minimax": {"transport": "anthropic_messages", "base_url_env_var": "MINIMAX_BASE_URL"},
    "minimax-oauth": {"transport": "anthropic_messages", "auth_type": "oauth_external",
                      "api": "https://api.minimax.io/anthropic", "name": "MiniMax OAuth"},
    "minimax-cn": {"transport": "anthropic_messages", "base_url_env_var": "MINIMAX_CN_BASE_URL"},
    "deepseek": {"base_url_env_var": "DEEPSEEK_BASE_URL"},
    "alibaba": {"base_url_env_var": "DASHSCOPE_BASE_URL"},
    "alibaba-coding-plan": {"base_url_env_var": "ALIBABA_CODING_PLAN_BASE_URL"},
    "bedrock": {"transport": "bedrock_converse", "auth_type": "aws_sdk"},
    "vertex": {"auth_type": "vertex"},
    "xai": {"transport": "codex_responses", "api": "https://api.x.ai/v1", "base_url_env_var": "XAI_BASE_URL"},
    "nvidia": {"api": "https://integrate.api.nvidia.com/v1", "base_url_env_var": "NVIDIA_BASE_URL"},
    "kimi-coding": {"api": "https://api.moonshot.cn/v1", "extra_env_vars": ("KIMI_API_KEY",),
                    "name": "Kimi Coding"},
    "ollama-cloud": {"api": "https://ollama.com/v1", "base_url_env_var": "OLLAMA_BASE_URL"},
    "fireworks": {"extra_env_vars": ("FIREWORKS_API_KEY",), "api": "https://api.fireworks.ai/inference/v1"},
    "commandcode": {"extra_env_vars": ("COMMANDCODE_API_KEY",), "api": "https://api.commandcode.ai/provider/v1"},
}

SYNTHETIC_ENV = {
    "nous": [],
    "openai-codex": [],
    "qwen-oauth": [],
    "minimax-oauth": [],
    "xai-oauth": [],
    "lmstudio": ["LM_API_KEY"],
    "openai-api": ["OPENAI_API_KEY"],
}


def infer_transport(npm: str, overlay: dict) -> str:
    if overlay.get("transport"):
        return overlay["transport"]
    npm = npm or ""
    if "anthropic" in npm:
        return "anthropic_messages"
    if "codex" in npm:
        return "codex_responses"
    return "openai_chat"


def compact_model(model: dict) -> dict:
    limit = model.get("limit") or {}
    out = {
        "name": model.get("name") or model.get("id") or "",
        "context": limit.get("context") or 0,
        "output": limit.get("output") or 0,
        "tool_call": bool(model.get("tool_call")),
        "reasoning": bool(model.get("reasoning")),
        "attachment": bool(model.get("attachment")),
    }
    cost = model.get("cost") or {}
    if isinstance(cost, dict) and (cost.get("input") is not None or cost.get("output") is not None):
        out["cost"] = {"input": cost.get("input"), "output": cost.get("output")}
    return out


def build(cache_path: pathlib.Path) -> dict:
    raw = json.loads(cache_path.read_text(encoding="utf-8"))
    providers: dict[str, dict] = {}
    for pid, p in raw.items():
        if not isinstance(p, dict):
            continue
        overlay = OVERLAYS.get(pid, {})
        env = list(p.get("env") or [])
        for extra in overlay.get("extra_env_vars", ()):
            if extra not in env:
                env.append(extra)
        name = p.get("name") or overlay.get("name") or pid
        entry = {
            "id": pid,
            "name": name,
            "api": overlay.get("api") or p.get("api") or "",
            "doc": p.get("doc") or "",
            "env": env,
            "transport": infer_transport(p.get("npm", ""), overlay),
            "auth_type": overlay.get("auth_type", "api_key"),
            "is_aggregator": bool(overlay.get("is_aggregator")),
            "base_url_env_var": overlay.get("base_url_env_var") or "",
            "models": {},
        }
        for mid, model in (p.get("models") or {}).items():
            if isinstance(model, dict):
                entry["models"][mid] = compact_model({**model, "id": mid})
        providers[pid] = entry

    for pid, overlay in OVERLAYS.items():
        if pid == "moa" or pid in providers:
            continue
        if not overlay.get("api"):
            continue
        providers[pid] = {
            "id": pid,
            "name": overlay.get("name") or pid,
            "api": overlay.get("api") or "",
            "doc": "",
            "env": list(SYNTHETIC_ENV.get(pid, [])),
            "transport": overlay.get("transport", "openai_chat"),
            "auth_type": overlay.get("auth_type", "api_key"),
            "is_aggregator": bool(overlay.get("is_aggregator")),
            "base_url_env_var": overlay.get("base_url_env_var") or "",
            "models": {},
        }
    return {
        "source": "hermes models.dev cache + HERMES_OVERLAYS",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"providers": len(providers),
                   "models": sum(len(p["models"]) for p in providers.values())},
        "providers": providers,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", default=str(DEFAULT_CACHE))
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args()
    cache = pathlib.Path(args.cache)
    if not cache.is_file():
        raise SystemExit(f"models.dev cache not found: {cache}")
    catalog = build(cache)
    output = pathlib.Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with gzip.open(output, "wb", compresslevel=9) as fh:
        fh.write(payload)
    print(json.dumps({"output": str(output), "raw_bytes": len(payload),
                      "gz_bytes": output.stat().st_size, **catalog["counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
