"""Model/provider resolution with fallback chains (Hermes-style ``custom:<name>``)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from . import settings


@dataclass
class ProviderSpec:
    name: str
    kind: str = "mock"
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    api_mode: str = "chat_completions"
    timeout: int = 120
    raw: dict = field(default_factory=dict)


def _key_from(spec: dict, env: dict) -> str:
    if spec.get("api_key"):
        return str(spec["api_key"])
    for field_name in ("key_env", "api_key_env"):
        var = spec.get(field_name)
        if var and env.get(var):
            return str(env[var])
    return ""


def resolve_provider(config: dict, env: dict | None = None) -> ProviderSpec:
    """Resolve the configured provider into a concrete spec (fail-closed on unknowns)."""
    environ = os.environ if env is None else env
    config = config or {}
    provider = str(config.get("provider") or "mock")
    model = config.get("model") or ""
    providers = config.get("providers") or {}

    if provider in ("mock", "echo"):
        return ProviderSpec(name=provider, kind=provider,
                            model=str(model or ("mock-model" if provider == "mock" else "echo")))

    if provider in ("openai", "openai-compatible"):
        pc = config.get("provider_config") or {}
        base = pc.get("base_url") or environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        key = pc.get("api_key") or environ.get("OPENAI_API_KEY", "")
        return ProviderSpec(name="openai", kind="openai-compatible",
                            model=str(model or pc.get("default_model", "")),
                            base_url=str(base), api_key=str(key),
                            api_mode=str(pc.get("api_mode", "chat_completions")),
                            timeout=int(pc.get("timeout", 120)), raw=dict(pc))

    name = provider.split(":", 1)[1] if provider.startswith("custom:") else provider
    spec = providers.get(name)
    if not isinstance(spec, dict):
        raise ValueError(f"unknown provider: {provider}")
    base = str(spec.get("base_url") or spec.get("api") or "")
    if not base:
        raise ValueError(f"provider '{name}' has no base_url")
    chosen_model = str(model or spec.get("default_model") or spec.get("model") or "")
    return ProviderSpec(name=name, kind="openai-compatible", model=chosen_model,
                        base_url=base, api_key=_key_from(spec, environ),
                        api_mode=str(spec.get("api_mode") or "chat_completions"),
                        timeout=int(spec.get("timeout", 120)), raw=dict(spec))


class FallbackProvider:
    """Try the primary provider, then each fallback in order; record what happened."""

    def __init__(self, providers: list, names: list | None = None):
        if not providers:
            raise ValueError("fallback chain requires at least one provider")
        self.providers = list(providers)
        self.names = list(names or [getattr(p, "name", type(p).__name__) for p in providers])
        self.used_index = 0
        self.errors: list[str] = []

    def complete(self, messages, tools, model=None):
        last_exc = None
        for index, provider in enumerate(self.providers):
            try:
                response = provider.complete(messages, tools, model=model)
            except Exception as exc:  # fall through to the next provider
                last_exc = exc
                self.errors.append(f"{self.names[index]}: {type(exc).__name__}: {exc}")
                continue
            self.used_index = index
            return response
        raise last_exc if last_exc is not None else RuntimeError("no provider available")


def build_provider_chain(config: dict, env: dict | None = None) -> FallbackProvider:
    from .providers import build_single_provider

    config = config or {}
    entries = [config]
    for fallback in config.get("fallback_providers") or []:
        if isinstance(fallback, dict):
            merged = dict(config)
            merged.update(fallback)
            merged["fallback_providers"] = []
            entries.append(merged)
    built = []
    names = []
    for entry in entries:
        provider = build_single_provider(entry, env=env)
        built.append(provider)
        names.append(str(entry.get("provider") or "mock"))
    return FallbackProvider(built, names)


def list_models(config: dict, env: dict | None = None) -> list[str]:
    models: set[str] = set()
    if str(config.get("provider") or "mock") in ("mock", "echo"):
        models.update({"mock-model", "echo"})
    if config.get("model"):
        models.add(str(config["model"]))
    for name, spec in (config.get("providers") or {}).items():
        if not isinstance(spec, dict):
            continue
        for item in spec.get("models") or []:
            models.add(str(item))
        for key in ("default_model", "model"):
            if spec.get(key):
                models.add(str(spec[key]))
    for fallback in config.get("fallback_providers") or []:
        if isinstance(fallback, dict) and fallback.get("model"):
            models.add(str(fallback["model"]))
    return sorted(models)


def set_default_model(home, model: str, provider: str | None = None) -> dict:
    data = settings.load_home_config(home)
    data["model"] = model
    if provider:
        data["provider"] = provider
    settings.save_home_config(home, data)
    return data


def add_provider(home, name: str, *, base_url: str = "", key_env: str = "", model: str = "",
                 models: list | None = None, api_mode: str = "", api_key: str = "",
                 default_model: str = "") -> dict:
    data = settings.load_home_config(home)
    providers = data.setdefault("providers", {})
    entry = providers.setdefault(name, {})
    if base_url:
        entry["base_url"] = base_url
    if key_env:
        entry["key_env"] = key_env
    if api_key:
        entry["api_key"] = api_key
    if model:
        entry["model"] = model
    if default_model:
        entry["default_model"] = default_model
    if models is not None:
        entry["models"] = list(models)
    if api_mode:
        entry["api_mode"] = api_mode
    settings.save_home_config(home, data)
    return entry


def remove_provider(home, name: str, force: bool = False) -> bool:
    data = settings.load_home_config(home)
    active = str(data.get("provider") or "")
    if active in (name, f"custom:{name}") and not force:
        raise ValueError(f"provider '{name}' is active; use --force or switch model first")
    providers = data.get("providers") or {}
    if name not in providers:
        return False
    del providers[name]
    settings.save_home_config(home, data)
    return True
