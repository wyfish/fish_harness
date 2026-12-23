"""Model/provider resolution with fallback chains (Hermes-style ``custom:<name>``)."""
from __future__ import annotations

import inspect
import os
from dataclasses import dataclass, field

from . import settings


def _accepts_cancel(provider, method: str = "complete") -> bool:
    try:
        sig = inspect.signature(getattr(provider, method))
    except (AttributeError, TypeError, ValueError):
        return False
    return "cancel_event" in sig.parameters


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
    config = config or {}
    environ = settings.env_with_dotenv(config.get("home"), env)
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
        from .providers import normalize_api_mode
        return ProviderSpec(name="openai", kind="openai-compatible",
                            model=str(model or pc.get("default_model", "")),
                            base_url=str(base), api_key=str(key),
                            api_mode=normalize_api_mode(pc.get("api_mode", "chat_completions")),
                            timeout=int(pc.get("timeout", 120)), raw=dict(pc))

    name = provider.split(":", 1)[1] if provider.startswith("custom:") else provider
    spec = providers.get(name)
    if not isinstance(spec, dict):
        raise ValueError(f"unknown provider: {provider}")
    base = str(spec.get("base_url") or spec.get("api") or "")
    if not base and spec.get("transport") == "bedrock_converse":
        raise ValueError(f"provider '{name}' uses bedrock_converse (not supported by fish chat_completions)")
    if not base:
        raise ValueError(f"provider '{name}' has no base_url")
    chosen_model = str(model or spec.get("default_model") or spec.get("model") or "")
    from .providers import normalize_api_mode
    return ProviderSpec(name=name, kind="openai-compatible", model=chosen_model,
                        base_url=base, api_key=_key_from(spec, environ),
                        api_mode=normalize_api_mode(spec.get("api_mode") or "chat_completions"),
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

    def complete(self, messages, tools, model=None, cancel_event=None):
        last_exc = None
        for index, provider in enumerate(self.providers):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            try:
                if _accepts_cancel(provider):
                    response = provider.complete(messages, tools, cancel_event=cancel_event)
                else:
                    response = provider.complete(messages, tools)
            except Exception as exc:  # fall through to the next provider
                if cancel_event is not None and cancel_event.is_set():
                    raise
                last_exc = exc
                self.errors.append(f"{self.names[index]}: {type(exc).__name__}: {exc}")
                continue
            self.used_index = index
            return response
        raise last_exc if last_exc is not None else RuntimeError("no provider available")

    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None,
                        cancel_event=None):
        last_exc = None
        for index, provider in enumerate(self.providers):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            if not hasattr(provider, "complete_stream"):
                continue
            try:
                kwargs = {"model": None, "on_delta": on_delta, "on_reasoning": on_reasoning}
                if _accepts_cancel(provider, "complete_stream"):
                    kwargs["cancel_event"] = cancel_event
                response = provider.complete_stream(messages, tools, **kwargs)
            except Exception as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise
                last_exc = exc
                self.errors.append(f"{self.names[index]}: {type(exc).__name__}: {exc}")
                continue
            self.used_index = index
            return response
        if last_exc is not None:
            raise last_exc
        return self.complete(messages, tools, cancel_event=cancel_event)

    @property
    def name(self):
        try:
            return self.names[self.used_index]
        except Exception:
            return type(self).__name__

    @property
    def model(self):
        return getattr(self.providers[self.used_index], "model", "")

    @property
    def supports_images(self):
        return bool(getattr(self.providers[self.used_index], "supports_images", False))

    @property
    def max_images(self):
        return int(getattr(self.providers[self.used_index], "max_images", 0) or 0)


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
        raw_models = spec.get("models")
        if isinstance(raw_models, dict):
            raw_models = list(raw_models.keys())
        for item in raw_models or []:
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


def _provider_name(provider_id: str | None) -> str:
    value = str(provider_id or "")
    return value.split(":", 1)[1] if value.startswith("custom:") else value


def _normalize_models(raw) -> list[str]:
    if isinstance(raw, dict):
        items = list(raw.keys())
    elif isinstance(raw, str):
        items = raw.split(",")
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        items = []
    out: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def set_active_model(home, model: str, provider: str | None = None,
                     add_if_missing: bool = True) -> dict:
    """Set active model/provider; optionally append a missing model to the provider."""
    model = str(model or "").strip()
    if not model:
        raise ValueError("model is required")
    data = settings.load_home_config(home)
    added = False
    name = _provider_name(provider)
    providers = data.get("providers") or {}
    if add_if_missing and name and isinstance(providers.get(name), dict):
        entry = providers[name]
        current = _normalize_models(entry.get("models"))
        if model not in current:
            current.append(model)
            entry["models"] = current
            added = True
    data["model"] = model
    if provider:
        data["provider"] = provider
    settings.save_home_config(home, data)
    return {"model": model, "provider": provider or data.get("provider"), "added_model": added}


def add_provider_model(home, name: str, model: str) -> dict:
    model = str(model or "").strip()
    if not model:
        raise ValueError("model is required")
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    if name not in providers or not isinstance(providers[name], dict):
        raise KeyError(f"unknown provider: {name}")
    entry = providers[name]
    current = _normalize_models(entry.get("models"))
    if model not in current:
        current.append(model)
    entry["models"] = current
    settings.save_home_config(home, data)
    return entry


def add_provider_models(home, name: str, models_list) -> tuple[dict, list[str]]:
    items = _normalize_models(models_list)
    if not items:
        raise ValueError("models are required")
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    if name not in providers or not isinstance(providers[name], dict):
        raise KeyError(f"unknown provider: {name}")
    entry = providers[name]
    current = _normalize_models(entry.get("models"))
    added = [item for item in items if item not in current]
    if added:
        entry["models"] = current + added
        settings.save_home_config(home, data)
    return entry, added


def rename_provider_model(home, name: str, old: str, new: str,
                          context_window: int | None = None) -> dict:
    old = str(old or "").strip()
    new = str(new or "").strip()
    if not new:
        raise ValueError("new model is required")
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    if name not in providers or not isinstance(providers[name], dict):
        raise KeyError(f"unknown provider: {name}")
    entry = providers[name]
    current = _normalize_models(entry.get("models"))
    if old not in current:
        raise KeyError(f"unknown model: {old}")
    replaced: list[str] = []
    for item in current:
        target = new if item == old else item
        if target not in replaced:
            replaced.append(target)
    entry["models"] = replaced
    if entry.get("default_model") == old:
        entry["default_model"] = new
    if entry.get("model") == old:
        entry["model"] = new
    windows = data.get("model_context_windows")
    if not isinstance(windows, dict):
        windows = {}
    if old in windows and old != new:
        windows[new] = windows.pop(old)
    if context_window is not None and str(context_window) != "":
        try:
            window_value = int(context_window)
        except (TypeError, ValueError):
            raise ValueError("context_window must be an integer")
        if window_value <= 0:
            raise ValueError("context_window must be positive")
        windows[new] = window_value
        data["model_context_windows"] = windows
    elif windows:
        data["model_context_windows"] = windows
    if data.get("model") == old and _provider_name(data.get("provider")) == name:
        data["model"] = new
    settings.save_home_config(home, data)
    return entry


def remove_provider_model(home, name: str, model: str) -> dict:
    model = str(model or "").strip()
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    if name not in providers or not isinstance(providers[name], dict):
        raise KeyError(f"unknown provider: {name}")
    entry = providers[name]
    current = _normalize_models(entry.get("models"))
    if model not in current:
        raise KeyError(f"unknown model: {model}")
    current = [item for item in current if item != model]
    entry["models"] = current
    if entry.get("default_model") == model:
        entry["default_model"] = current[0] if current else ""
    windows = data.get("model_context_windows")
    if isinstance(windows, dict) and model in windows:
        windows.pop(model, None)
        data["model_context_windows"] = windows
    if data.get("model") == model and _provider_name(data.get("provider")) == name:
        data["model"] = entry.get("default_model") or ""
    settings.save_home_config(home, data)
    return entry


def fetch_provider_models(home, name: str, config: dict | None = None,
                          timeout: float = 8.0) -> dict:
    """Query provider GET /models and merge the returned ids into the provider config."""
    config = dict(config or settings.load_home_config(home))
    config.setdefault("home", str(home))
    if name not in (config.get("providers") or {}):
        raise KeyError(f"unknown provider: {name}")
    probe = test_provider(home, name, config, timeout=timeout)
    if not probe.get("ok"):
        return {"ok": False, "provider": name, "error": probe.get("error") or "probe failed",
                "status": probe.get("status"), "added": [],
                "models": _normalize_models((settings.load_home_config(home).get("providers") or {})
                                            .get(name, {}).get("models")) if isinstance(
                    (settings.load_home_config(home).get("providers") or {}).get(name), dict) else []}
    remote = [str(item) for item in (probe.get("models") or [])]
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    entry = providers.get(name)
    if not isinstance(entry, dict):
        raise KeyError(f"unknown provider: {name}")
    current = _normalize_models(entry.get("models"))
    added = [item for item in remote if item not in current]
    merged = current + added
    entry["models"] = merged
    settings.save_home_config(home, data)
    return {"ok": True, "provider": name, "models": merged, "added": added,
            "remote_count": len(remote), "status": probe.get("status")}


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
        if isinstance(models, dict):
            models = list(models.keys())
        elif isinstance(models, str):
            models = [item.strip() for item in models.split(",") if item.strip()]
        entry["models"] = [str(item) for item in models]
    if api_mode:
        from .providers import normalize_api_mode
        entry["api_mode"] = normalize_api_mode(api_mode)
    if base_url:
        entry.pop("api", None)
    settings.save_home_config(home, data)
    return entry


def update_provider(home, name: str, fields: dict) -> dict:
    data = settings.load_home_config(home)
    providers = data.get("providers") or {}
    if name not in providers:
        raise KeyError(f"unknown provider: {name}")
    entry = providers[name]
    for source, target in (("base_url", "base_url"), ("api", "base_url"), ("key_env", "key_env"),
                           ("default_model", "default_model"), ("model", "model"),
                           ("api_mode", "api_mode"), ("name", "name")):
        if fields.get(source) not in (None, ""):
            if source == "api_mode":
                from .providers import normalize_api_mode
                entry[target] = normalize_api_mode(fields[source])
            else:
                entry[target] = str(fields[source])
    if "models" in fields and fields["models"] is not None:
        models = fields["models"]
        if isinstance(models, str):
            models = [item.strip() for item in models.split(",") if item.strip()]
        elif isinstance(models, dict):
            models = list(models.keys())
        entry["models"] = [str(item) for item in models]
    settings.save_home_config(home, data)
    return entry


def provider_key_status(home, name: str, config: dict | None = None,
                        env: dict | None = None) -> dict:
    """Report whether a provider's key env var is available (never returns the value)."""
    cfg = config or settings.load_home_config(home)
    providers = cfg.get("providers") or {}
    spec = providers.get(name) or {}
    key_env = str(spec.get("key_env") or spec.get("api_key_env") or "")
    base_env = dict(os.environ if env is None else env)
    dotenv = settings.load_dotenv(home)
    if spec.get("api_key"):
        return {"key_env": key_env, "configured": True, "source": "config"}
    if key_env and base_env.get(key_env):
        return {"key_env": key_env, "configured": True, "source": "env"}
    if key_env and dotenv.get(key_env):
        return {"key_env": key_env, "configured": True, "source": "dotenv"}
    return {"key_env": key_env, "configured": False, "source": "missing"}


def test_provider(home, name: str, config: dict | None = None, timeout: float = 5.0) -> dict:
    """Probe a provider's /models endpoint; returns ok/status/models/error (offline-safe)."""
    import json as _json
    import urllib.error
    import urllib.request

    cfg = dict(config or settings.load_home_config(home))
    cfg.setdefault("home", str(home))
    if name in ("mock", "echo"):
        return {"ok": True, "provider": name, "status": 200, "models": [], "builtin": True}
    providers = cfg.get("providers") or {}
    if name not in providers:
        raise KeyError(f"unknown provider: {name}")
    active = f"custom:{name}" if name in providers else name
    spec = resolve_provider({**cfg, "provider": active, "model": ""}, env=None)
    url = spec.base_url.rstrip("/") + "/models"
    headers = {"Accept": "application/json"}
    if spec.api_key:
        if spec.api_mode == "anthropic_messages":
            headers["x-api-key"] = spec.api_key
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = f"Bearer {spec.api_key}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    result = {"ok": False, "provider": name, "url": url, "status": None, "models": [], "error": ""}
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result["status"] = response.status
            raw = response.read().decode("utf-8", errors="replace")
        try:
            payload = _json.loads(raw)
        except ValueError:
            payload = {}
        items = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(items, list):
            result["models"] = [str(item.get("id")) for item in items if isinstance(item, dict) and item.get("id")][:50]
        result["ok"] = 200 <= int(result["status"] or 0) < 300
        if not result["ok"]:
            result["error"] = f"HTTP {result['status']}"
    except urllib.error.HTTPError as exc:
        result["status"] = exc.code
        result["error"] = f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:  # network/offline failures are reported, never raised
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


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
