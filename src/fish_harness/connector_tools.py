"""Connector action tool: controlled HTTP calls using stored connector tokens.

Endpoints are configured explicitly in ``config["connector_endpoints"]`` (keyed
by account alias, slug, or ``*`` fallback) with ``base_url``; the model cannot
supply arbitrary URLs (SSRF-safe).  Non-GET methods are refused unless
``connector_write_enabled`` is true.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .connections import ConnectionStore

_ALLOWED_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def _endpoint_for(config: dict, connection: str) -> dict | None:
    endpoints = (config or {}).get("connector_endpoints") or {}
    if not isinstance(endpoints, dict) or not endpoints:
        return None
    if connection in endpoints and isinstance(endpoints[connection], dict):
        return endpoints[connection]
    lowered = connection.lower()
    for key, value in endpoints.items():
        if str(key).lower() == lowered and isinstance(value, dict):
            return value
    return endpoints.get("*") if isinstance(endpoints.get("*"), dict) else None


def _resolve_account(home, connection: str) -> tuple[dict, dict]:
    store = ConnectionStore(home)
    accounts = store.accounts()
    token = str(connection or "").strip()
    for account in accounts:
        if token in (account.get("id"), account.get("alias"), account.get("slug")):
            creds = (store._credentials() or {}).get(account["id"]) or {}
            return account, creds
    raise KeyError(f"unknown connector account: {connection}")


def _safe_path(base_url: str, path: str) -> str:
    raw = str(path or "/").strip()
    if not raw.startswith("/") or raw.startswith("//") or "://" in raw:
        raise ValueError("connector path must be a relative path starting with '/'")
    if ".." in raw.split("/"):
        raise ValueError("connector path must not contain '..'")
    if not base_url:
        raise ValueError("connector endpoint requires base_url")
    parts = urllib.parse.urlsplit(base_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("connector base_url must be http(s)")
    return base_url.rstrip("/") + raw


def connector_request(runtime, args: dict) -> str:
    connection = str(args.get("connection") or "").strip()
    if not connection:
        raise ValueError("connection is required")
    method = str(args.get("method") or "GET").upper()
    if method not in _ALLOWED_METHODS:
        raise ValueError(f"unsupported connector method: {method}")
    cfg = getattr(runtime, "config", {}) or {}
    if method != "GET" and not bool(cfg.get("connector_write_enabled", False)):
        raise ValueError("connector write methods are disabled (set connector_write_enabled=true)")
    account, creds = _resolve_account(runtime.home, connection)
    endpoint = (_endpoint_for(cfg, connection)
                or _endpoint_for(cfg, str(account.get("alias") or ""))
                or _endpoint_for(cfg, str(account.get("slug") or "")))
    if endpoint is None:
        raise KeyError(f"no configured endpoint for connector: {connection}")
    base_url = str(endpoint.get("base_url") or "")
    url = _safe_path(base_url, str(args.get("path") or "/"))
    query = args.get("query")
    if isinstance(query, dict) and query:
        url += "?" + urllib.parse.urlencode({k: v for k, v in query.items()
                                              if v is not None}, doseq=True)
    headers = {"Accept": "application/json"}
    for key, value in (endpoint.get("headers") or {}).items():
        headers[str(key)] = str(value)
    token = str(creds.get("token") or creds.get("access_token") or "")
    if token:
        header = str(endpoint.get("auth_header") or "Authorization")
        prefix = str(endpoint.get("auth_prefix") if endpoint.get("auth_prefix") is not None else "Bearer ")
        headers[header] = prefix + token
    payload = None
    if method in ("POST", "PUT", "PATCH"):
        payload = json.dumps(args.get("body") if isinstance(args.get("body"), dict)
                             else (args.get("body") or {})).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=payload, method=method, headers=headers)
    timeout = 15.0
    try:
        timeout = max(1.0, min(60.0, float(endpoint.get("timeout") or 15)))
    except (TypeError, ValueError):
        timeout = 15.0
    try:
        # Never follow redirects: urllib would forward the Authorization header
        # to the redirect target, leaking a stored connector token.
        opener = urllib.request.build_opener(_BlockRedirect())
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(200_000).decode("utf-8", "replace")
            status = int(getattr(response, "status", 200) or 200)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(2000).decode("utf-8", "replace")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return json.dumps({"ok": False, "status": int(exc.code), "error": body[:1000],
                           "connection": account.get("alias") or account.get("slug")},
                          ensure_ascii=False)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
        raise RuntimeError(f"connector request failed: {type(exc).__name__}: {exc}") from exc
    try:
        body_json = json.loads(raw)
    except ValueError:
        body_json = raw[:8000]
    return json.dumps({"ok": 200 <= status < 300, "status": status,
                       "connection": account.get("alias") or account.get("slug"),
                       "body": body_json}, ensure_ascii=False)


class _BlockRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, int(code),
                                     f"redirect blocked: {code}", headers, fp)
