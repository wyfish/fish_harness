"""OAuth 2.1 helpers for HTTP MCP servers (PKCE, token storage, refresh)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request


class OAuthError(RuntimeError):
    pass


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _post_form(url: str, fields: dict, timeout: float = 15) -> dict:
    data = urllib.parse.urlencode({k: v for k, v in fields.items() if v is not None}).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")[:400]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        raise OAuthError(f"oauth token endpoint HTTP {exc.code}: {body or exc.reason}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise OAuthError(f"oauth token request failed: {exc}") from exc
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise OAuthError(f"oauth token endpoint returned invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise OAuthError("oauth token endpoint returned an unexpected payload")
    return payload


def _fetch_json(url: str, timeout: float = 10) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        raise OAuthError(f"oauth metadata request failed: {exc}") from exc
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise OAuthError(f"oauth metadata invalid JSON: {exc}") from exc
    return payload if isinstance(payload, dict) else {}


def discover_metadata(resource_url: str, timeout: float = 10) -> dict:
    """Discover protected-resource and authorization-server metadata."""
    parts = urllib.parse.urlsplit(resource_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise OAuthError(f"unsupported MCP resource URL: {resource_url}")
    origin = f"{parts.scheme}://{parts.netloc}"
    metadata: dict = {}
    try:
        metadata.update(_fetch_json(origin + "/.well-known/oauth-protected-resource", timeout))
    except OAuthError:
        pass
    auth_servers = metadata.get("authorization_servers") or []
    issuer = str(auth_servers[0]) if auth_servers else origin
    issuer = issuer.rstrip("/")
    try:
        server_meta = _fetch_json(issuer + "/.well-known/oauth-authorization-server", timeout)
    except OAuthError:
        server_meta = {}
    if not server_meta:
        try:
            server_meta = _fetch_json(issuer + "/.well-known/openid-configuration", timeout)
        except OAuthError:
            server_meta = {}
    metadata.update(server_meta)
    if not metadata.get("authorization_endpoint") or not metadata.get("token_endpoint"):
        raise OAuthError("oauth metadata missing authorization/token endpoint")
    return metadata


class OAuthTokenStore:
    """Per-home token store (JSON file mode 0600) keyed by MCP server name."""

    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.path = self.home / "mcp_oauth.json"
        self.pending_path = self.home / "mcp_oauth_pending.json"

    def _read(self, path: pathlib.Path) -> dict:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _write(path: pathlib.Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        os.chmod(str(tmp), 0o600)
        tmp.replace(path)

    def get(self, server: str) -> dict:
        return dict(self._read(self.path).get(server) or {})

    def set(self, server: str, token: dict) -> None:
        data = self._read(self.path)
        data[server] = dict(token)
        self._write(self.path, data)

    def delete(self, server: str) -> None:
        data = self._read(self.path)
        if server in data:
            data.pop(server, None)
            self._write(self.path, data)

    def save_pending(self, server: str, pending: dict) -> None:
        data = self._read(self.pending_path)
        data[server] = dict(pending)
        self._write(self.pending_path, data)

    def pop_pending(self, server: str) -> dict:
        data = self._read(self.pending_path)
        pending = data.pop(server, None)
        if pending is not None:
            self._write(self.pending_path, data)
        return dict(pending or {})


class OAuthTokenManager:
    """Resolve/refresh bearer tokens for a configured HTTP MCP server.

    ``oauth`` config supports the authorization-code + PKCE flow (via
    :meth:`authorization_url` / :meth:`complete_authorization`) and the
    ``refresh_token`` / ``client_credentials`` grants for unattended refresh.
    """

    def __init__(self, server: str, oauth: dict, home, timeout: float = 15):
        self.server = str(server)
        self.oauth = dict(oauth or {})
        self.timeout = float(timeout or 15)
        self.store = OAuthTokenStore(home)

    def _client_fields(self) -> dict:
        fields = {"client_id": self.oauth.get("client_id")}
        if self.oauth.get("client_secret"):
            fields["client_secret"] = self.oauth.get("client_secret")
        return fields

    def _save_token(self, payload: dict) -> dict:
        token = dict(payload)
        expires_in = token.get("expires_in")
        try:
            if expires_in is not None:
                token["expires_at"] = time.time() + float(expires_in)
        except (TypeError, ValueError):
            pass
        self.store.set(self.server, token)
        return token

    def _refresh(self, stored: dict) -> str:
        endpoint = self.oauth.get("token_endpoint")
        if not endpoint:
            raise OAuthError("oauth token_endpoint is not configured")
        fields = self._client_fields()
        if stored.get("refresh_token") or self.oauth.get("refresh_token"):
            fields.update({"grant_type": "refresh_token",
                           "refresh_token": stored.get("refresh_token") or self.oauth.get("refresh_token")})
            if self.oauth.get("scope") or self.oauth.get("scopes"):
                fields["scope"] = self._scope_text()
        elif self.oauth.get("client_secret"):
            fields["grant_type"] = "client_credentials"
            if self.oauth.get("scope") or self.oauth.get("scopes"):
                fields["scope"] = self._scope_text()
        else:
            raise OAuthError("oauth authorization required (no refresh token or client credentials)")
        payload = _post_form(str(endpoint), fields, timeout=self.timeout)
        if payload.get("error"):
            raise OAuthError(f"oauth refresh failed: {payload.get('error')} {payload.get('error_description') or ''}".strip())
        if not payload.get("access_token"):
            raise OAuthError("oauth token endpoint returned no access_token")
        if not payload.get("refresh_token") and stored.get("refresh_token"):
            payload["refresh_token"] = stored["refresh_token"]
        token = self._save_token(payload)
        return str(token["access_token"])

    def _scope_text(self) -> str:
        scopes = self.oauth.get("scopes") or self.oauth.get("scope") or []
        if isinstance(scopes, str):
            return scopes
        return " ".join(str(item) for item in scopes if item)

    def token(self, force_refresh: bool = False) -> str | None:
        stored = self.store.get(self.server)
        if not force_refresh and stored.get("access_token"):
            expires_at = stored.get("expires_at")
            if expires_at is None or float(expires_at) > time.time() + 30:
                return str(stored["access_token"])
        if stored.get("refresh_token") or self.oauth.get("refresh_token") or self.oauth.get("client_secret"):
            return self._refresh(stored)
        if stored.get("access_token"):
            return str(stored["access_token"])
        return None

    def _endpoints(self) -> dict:
        if self.oauth.get("authorization_endpoint") and self.oauth.get("token_endpoint"):
            return dict(self.oauth)
        resource = self.oauth.get("resource") or self.oauth.get("url") or ""
        if not resource:
            raise OAuthError("oauth endpoint metadata unavailable; set authorization_endpoint/token_endpoint")
        metadata = discover_metadata(str(resource), timeout=self.timeout)
        merged = {**metadata, **self.oauth}
        self.oauth = merged
        return merged

    def authorization_url(self) -> dict:
        meta = self._endpoints()
        endpoint = str(meta.get("authorization_endpoint") or "")
        client_id = str(self.oauth.get("client_id") or meta.get("client_id") or "")
        redirect_uri = str(self.oauth.get("redirect_uri") or "http://127.0.0.1/fish-mcp-oauth-callback")
        if not endpoint:
            raise OAuthError("oauth authorization_endpoint is not configured")
        verifier, challenge = pkce_pair()
        state = secrets.token_urlsafe(24)
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        scope = self._scope_text()
        if scope:
            params["scope"] = scope
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
        self.store.save_pending(self.server, {
            "state": state, "code_verifier": verifier, "redirect_uri": redirect_uri,
            "client_id": client_id, "created_at": time.time()})
        return {"authorization_url": f"{endpoint}?{query}", "state": state}

    def complete_authorization(self, code: str, state: str) -> dict:
        pending = self.store.pop_pending(self.server)
        if not pending or not pending.get("state"):
            raise OAuthError("no pending oauth authorization for server")
        if not secrets.compare_digest(str(pending.get("state")), str(state or "")):
            raise OAuthError("oauth state mismatch")
        meta = self._endpoints()
        endpoint = str(meta.get("token_endpoint") or "")
        fields = {
            "grant_type": "authorization_code",
            "code": str(code),
            "redirect_uri": pending.get("redirect_uri"),
            "client_id": pending.get("client_id") or self.oauth.get("client_id"),
            "code_verifier": pending.get("code_verifier"),
        }
        if self.oauth.get("client_secret"):
            fields["client_secret"] = self.oauth.get("client_secret")
        payload = _post_form(endpoint, fields, timeout=self.timeout)
        if payload.get("error"):
            raise OAuthError(f"oauth exchange failed: {payload.get('error')} {payload.get('error_description') or ''}".strip())
        if not payload.get("access_token"):
            raise OAuthError("oauth token endpoint returned no access_token")
        return self._save_token(payload)
