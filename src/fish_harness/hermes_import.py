"""Import Hermes provider/model configuration and referenced API keys.

Reads ``<hermes_dir>/config.yaml`` (providers, model, fallback_providers) and
``<hermes_dir>/.env``; writes fish_harness home ``config.json`` providers /
active model and copies only the referenced key variables into
``<fish_home>/.env`` (mode 0600). Secret values never appear in the summary.
"""
from __future__ import annotations

import os
import pathlib
from datetime import datetime

from . import hermes_catalog, settings
from .config import fish_home


def _scalar(text: str):
    value = text.strip()
    if not value:
        return ""
    if value[0] in "[{":
        try:
            import ast
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return value
    if (value.startswith("'") and value.endswith("'")) or (value.startswith('"') and value.endswith('"')):
        return value[1:-1]
    lowered = value.lower()
    if lowered in ("true", "yes"):
        return True
    if lowered in ("false", "no"):
        return False
    if lowered in ("null", "~"):
        return None
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _mini_yaml(text: str) -> dict:
    """Tiny YAML subset parser (mappings, lists, flow collections) for when PyYAML is absent."""
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        lines.append((indent, raw.strip()))

    def parse_block(index: int, indent: int):
        if index >= len(lines):
            return {}, index
        if lines[index][1].startswith("- "):
            items = []
            while index < len(lines) and lines[index][0] == indent and lines[index][1].startswith("- "):
                content = lines[index][1][2:].strip()
                index += 1
                if ":" in content and not content.startswith(("{", "[")):
                    key, _, rest = content.partition(":")
                    item = {key.strip(): _scalar(rest)}
                    while index < len(lines) and lines[index][0] > indent:
                        sub_indent, sub = lines[index]
                        if ":" in sub:
                            sk, _, sv = sub.partition(":")
                            item[sk.strip()] = _scalar(sv)
                        index += 1
                    items.append(item)
                else:
                    items.append(_scalar(content))
            return items, index
        mapping: dict = {}
        while index < len(lines) and lines[index][0] == indent and not lines[index][1].startswith("- "):
            line = lines[index][1]
            if ":" not in line:
                index += 1
                continue
            key, _, rest = line.partition(":")
            key = key.strip()
            rest = rest.strip()
            index += 1
            if rest:
                mapping[key] = _scalar(rest)
            elif index < len(lines) and lines[index][0] > indent:
                value, index = parse_block(index, lines[index][0])
                mapping[key] = value
            else:
                mapping[key] = {}
        return mapping, index

    parsed, _ = parse_block(0, lines[0][0] if lines else 0)
    return parsed if isinstance(parsed, dict) else {}


def load_yaml(text: str) -> dict:
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else {}
    except ImportError:
        return _mini_yaml(text)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        return _mini_yaml(text)


def _model_list(spec: dict) -> list[str]:
    models = spec.get("models")
    if isinstance(models, dict):
        return [str(key) for key in models.keys()]
    if isinstance(models, (list, tuple)):
        return [str(item) for item in models]
    if isinstance(models, str):
        return [item.strip() for item in models.split(",") if item.strip()]
    return []


def _normalize_provider(name: str, spec: dict) -> dict:
    entry: dict = {}
    if spec.get("name"):
        entry["name"] = str(spec["name"])
    base = spec.get("base_url") or spec.get("api") or ""
    if base:
        entry["base_url"] = str(base).rstrip("/") if str(base).startswith("http") else str(base)
    key_env = spec.get("key_env") or spec.get("api_key_env") or ""
    if not key_env:
        catalog = hermes_catalog.get_provider(name)
        env = (catalog or {}).get("env") or []
        key_env = env[0] if env else ""
    if key_env:
        entry["key_env"] = str(key_env)
    models = _model_list(spec)
    default_model = str(spec.get("default_model") or spec.get("model") or (models[0] if models else ""))
    if default_model:
        entry["default_model"] = default_model
        if default_model not in models:
            models = models + [default_model]
    if models:
        entry["models"] = models
    api_mode = spec.get("api_mode") or spec.get("transport") or "chat_completions"
    try:
        from .providers import normalize_api_mode
        api_mode = normalize_api_mode(str(api_mode))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        # Unknown transports (e.g. bedrock_converse) cannot be dispatched by the
        # OpenAI-compatible client; fall back to chat_completions and keep the
        # original transport for transparency instead of failing at chat time.
        api_mode = "chat_completions"
        entry["transport_unsupported"] = True
    entry["api_mode"] = str(api_mode)
    if spec.get("transport"):
        entry["transport"] = str(spec["transport"])
    return entry


def import_hermes(hermes_dir=None, fish_home=None, copy_keys: bool = True) -> dict:
    hermes_path = pathlib.Path(hermes_dir or os.environ.get("HERMES_HOME")
                               or (pathlib.Path.home() / ".hermes")).expanduser()
    home = pathlib.Path(fish_home or fish_home_path()).expanduser()
    config_path = hermes_path / "config.yaml"
    if not config_path.is_file():
        raise FileNotFoundError(f"hermes config not found: {config_path}")
    document = load_yaml(config_path.read_text(encoding="utf-8", errors="replace"))

    fish_cfg = settings.load_home_config(home)
    fish_providers = fish_cfg.setdefault("providers", {})
    imported: list[str] = []
    models_removed_from_old: set = set()
    models_imported_total = 0
    for name, spec in (document.get("providers") or {}).items():
        if not isinstance(spec, dict):
            continue
        entry = _normalize_provider(str(name), spec)
        if not entry.get("base_url"):
            continue
        catalog = hermes_catalog.get_provider(str(name))
        if catalog:
            catalog_models = list((catalog.get("models") or {}).keys())
            declared = list(entry.get("models") or [])
            combined: list[str] = []
            for item in declared + catalog_models:
                if item and item not in combined:
                    combined.append(item)
            if combined:
                entry["models"] = combined
        existing = fish_providers.get(str(name))
        merged = dict(existing) if isinstance(existing, dict) else {}
        merged.update(entry)
        fish_providers[str(name)] = merged
        imported.append(str(name))
        models_imported_total += len(entry.get("models") or [])

    active_model = ""
    active_provider = ""
    model_cfg = document.get("model")
    api_mode = ""
    if isinstance(model_cfg, dict):
        active_model = str(model_cfg.get("default") or model_cfg.get("model") or "")
        provider_value = str(model_cfg.get("provider") or "")
        active_provider = provider_value.split(":", 1)[1] if provider_value.startswith("custom:") else provider_value
        api_mode = str(model_cfg.get("api_mode") or "")
    elif isinstance(model_cfg, str):
        active_model = model_cfg.strip()
    if active_provider and active_provider not in fish_providers:
        catalog = hermes_catalog.get_provider(active_provider)
        if catalog and catalog.get("api"):
            env = catalog.get("env") or []
            fish_providers[active_provider] = {
                "name": catalog.get("name") or active_provider,
                "base_url": str(catalog["api"]).rstrip("/"),
                "key_env": env[0] if env else "",
                "default_model": active_model,
                "models": [active_model] if active_model else [],
                "api_mode": api_mode or "chat_completions",
            }
            imported.append(active_provider)
    if active_model:
        fish_cfg["model"] = active_model
    if active_provider:
        fish_cfg["provider"] = active_provider
    if api_mode and active_provider in fish_providers and isinstance(fish_providers[active_provider], dict):
        fish_providers[active_provider].setdefault("api_mode", api_mode)

    fallbacks: list[dict] = []
    for item in document.get("fallback_providers") or []:
        if not isinstance(item, dict):
            continue
        provider_name = str(item.get("provider") or "")
        if provider_name.startswith("custom:"):
            provider_name = provider_name.split(":", 1)[1]
        model_name = str(item.get("model") or "")
        if provider_name and model_name:
            fallbacks.append({"provider": provider_name, "model": model_name})
    if fallbacks:
        fish_cfg["fallback_providers"] = fallbacks
    settings.save_home_config(home, fish_cfg)

    keys_imported: list[str] = []
    keys_existing: list[str] = []
    if copy_keys:
        hermes_env = settings.parse_dotenv(hermes_path / ".env")
        fish_env = settings.load_dotenv(home)
        referenced: set[str] = set()
        for name in imported:
            spec = fish_providers.get(name) or {}
            if isinstance(spec, dict) and spec.get("key_env"):
                referenced.add(str(spec["key_env"]))
        for key in sorted(referenced):
            value = hermes_env.get(key)
            if not value:
                continue
            if fish_env.get(key) or os.environ.get(key):
                keys_existing.append(key)
                continue
            settings.set_dotenv_value(home, key, value)
            keys_imported.append(key)

    return {
        "hermes_config": str(config_path),
        "fish_home": str(home),
        "providers_imported": sorted(set(imported)),
        "providers_count": len(set(imported)),
        "models_imported": models_imported_total,
        "active_model": {"model": fish_cfg.get("model"), "provider": fish_cfg.get("provider")},
        "fallback_count": len(fallbacks),
        "keys_imported": keys_imported,
        "keys_existing": keys_existing,
        "catalog_counts": hermes_catalog.counts(),
        "imported_at": datetime.now().isoformat(timespec="seconds"),
    }


def fish_home_path() -> str:
    return fish_home()
