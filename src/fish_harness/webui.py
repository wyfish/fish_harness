"""Desktop console: a dependency-free local HTTP dashboard over the fish home."""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .agents import AgentStore
from .auth import (AuditLog, UserStore, authorize, make_session_cookie,
                   verify_session_cookie)
from .config import load_config
from .conversations import ConversationIndex
from .mcp import McpManager
from .pluginsys import PluginManager
from .scheduler import CronStore
from .skillhub import SkillHub
from .workspaces import WorkspaceStore

_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>fish_harness console</title>
<style>
 body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:#0f172a;color:#e2e8f0}
 header{padding:14px 20px;background:#1e293b;font-weight:600;display:flex;gap:14px;align-items:center}
 main{display:grid;grid-template-columns:260px 1fr;height:calc(100vh - 52px)}
 aside{padding:14px;border-right:1px solid #334155;overflow:auto}
 section{padding:14px;display:flex;flex-direction:column;overflow:auto}
 #log{flex:1;overflow:auto;white-space:pre-wrap;background:#111827;border-radius:8px;padding:12px;margin-bottom:10px}
 form{display:flex;gap:8px} input{flex:1;padding:10px;border-radius:6px;border:1px solid #334155;background:#1e293b;color:#e2e8f0}
 button{padding:10px 16px;border-radius:6px;border:0;background:#38bdf8;color:#0f172a;font-weight:600}
 .item{padding:6px;border-bottom:1px solid #1e293b;font-size:13px;cursor:pointer}
</style>
</head>
<body>
<header><span>fish_harness console</span><span id="summary" style="font-weight:400;font-size:13px;color:#94a3b8"></span></header>
<main>
 <aside><div id="sessions"></div></aside>
 <section><div id="log"></div>
  <form id="chat"><input id="text" placeholder="Message the agent..."><button>Send</button></form>
 </section>
</main>
<script>
let sessionId = null;
async function api(path, options){ options = options || {}; options.credentials = 'same-origin'; const r = await fetch(path, options); return await r.json(); }
async function refresh(){
  const ov = await api('/api/overview');
  document.getElementById('summary').textContent =
    `${ov.model} @ ${ov.provider} · ${ov.sessions} sessions · ${ov.agents} agents · ${ov.workspaces} workspaces · ${ov.cron_jobs} cron · ${ov.skills} skills · ${ov.plugins} plugins · ${ov.mcp_servers} mcp`;
  const sessions = await api('/api/sessions');
  const list = document.getElementById('sessions');
  list.textContent = '';
  for (const s of sessions) {
    const el = document.createElement('div');
    el.className = 'item';
    el.textContent = (s.title || 'Untitled').slice(0, 28);
    el.dataset.id = s.id;
    el.addEventListener('click', () => { sessionId = el.dataset.id; });
    list.appendChild(el);
  }
}
document.getElementById('chat').onsubmit = async (e) => {
  e.preventDefault();
  const input = document.getElementById('text'); const text = input.value; if(!text) return;
  input.value = '';
  const log = document.getElementById('log');
  log.textContent += `\\n> ${text}\\n`;
  const res = await api('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({text, session_id: sessionId})});
  if(res.session_id) sessionId = res.session_id;
  log.textContent += `${res.reply || res.error || ''}\\n`.replace(/\\n\\n$/,'\\n');
  log.scrollTop = log.scrollHeight; refresh();
};
refresh();
</script>
</body>
</html>
"""


_LOGIN_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>fish_harness console login</title>
<style>
 body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:#0f172a;color:#e2e8f0;display:grid;place-items:center;height:100vh}
 form{background:#1e293b;padding:24px;border-radius:10px;display:flex;flex-direction:column;gap:10px;min-width:280px}
 input{padding:10px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#e2e8f0}
 button{padding:10px 16px;border-radius:6px;border:0;background:#38bdf8;color:#0f172a;font-weight:600}
 .error{color:#f87171;font-size:13px;min-height:16px}
</style>
</head>
<body>
<form id="login"><strong>fish_harness console</strong>
 <input id="token" type="password" autocomplete="off" placeholder="Console token" required>
 <button>Sign in</button><div id="err" class="error"></div></form>
<script>
document.getElementById('login').onsubmit = async (e) => {
  e.preventDefault();
  const token = document.getElementById('token').value;
  const res = await fetch('/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({token})});
  if (res.ok) { location.reload(); return; }
  document.getElementById('err').textContent = 'Invalid token';
};
</script>
</body>
</html>
"""


_REQUIRE_AUTH_UNSET = object()


class ConsoleServer:
    def __init__(self, home, cwd=".", config: dict | None = None,
                 host: str = "127.0.0.1", port: int = 8765, token: str | None = None,
                 require_auth=_REQUIRE_AUTH_UNSET):
        if require_auth is _REQUIRE_AUTH_UNSET:
            require_auth = bool(token)
        if require_auth and not token:
            raise ValueError("ConsoleServer requires a token when require_auth=True")
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.cwd = pathlib.Path(cwd).resolve()
        self.config = config if config is not None else load_config(self.cwd, home=self.home)
        self.host = host
        self.port = int(port)
        self.token = token
        self.require_auth = bool(require_auth)
        self.session_value = (hmac.new(str(token).encode("utf-8"), b"fish-console-session",
                                       hashlib.sha256).hexdigest() if token else "")
        self.users = UserStore(self.home)
        self.audit = AuditLog(self.home)
        self.httpd = None
        self.thread = None

    def session_secret(self) -> str:
        """HMAC key for session cookies: the console token, else a random
        per-home secret persisted 0600 (never a hard-coded constant)."""
        if self.token:
            return str(self.token)
        path = self.home / "console" / "session.key"
        try:
            existing = path.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        except OSError:
            pass
        secret = secrets.token_hex(32)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(secret)
            os.chmod(path, 0o600)
        except OSError:
            pass
        return secret

    # -- data -------------------------------------------------------------
    def overview(self) -> dict:
        conversations = ConversationIndex(self.home)
        cron = CronStore(self.home)
        hub = SkillHub(self.home, self.cwd)
        plugins = PluginManager(self.home, cwd=str(self.cwd), config=self.config)
        routes = 0
        routes_path = self.home / "gateway" / "sessions.json"
        if routes_path.is_file():
            try:
                routes = len(json.loads(routes_path.read_text()).get("routes") or {})
            except (OSError, ValueError):
                routes = 0
        return {
            "version": __version__,
            "home": str(self.home),
            "cwd": str(self.cwd),
            "model": self.config.get("model"),
            "provider": self.config.get("provider"),
            "sessions": len(conversations.list(include_archived=True)),
            "agents": len(AgentStore(self.home).list()),
            "workspaces": len(WorkspaceStore(self.home).list()),
            "skills": len(hub.library().list()),
            "plugins": len(plugins.discover()),
            "cron_jobs": len(cron.jobs()),
            "mcp_servers": len((self.config.get("mcp_servers") or {})),
            "gateway_routes": routes,
        }

    def chat(self, text: str, session_id: str | None = None) -> dict:
        from . import runtime_cache
        from .platform_utils import file_lock
        from .types import UserInput

        config = copy.deepcopy(self.config)
        conversations = ConversationIndex(self.home)
        if session_id:
            sid = str(session_id)
        else:
            row = conversations.create(source="desktop", title=(text or "")[:40],
                                       cwd=str(self.cwd),
                                       model=str(config.get("model", "mock-model")),
                                       provider=str(config.get("provider", "mock")))
            sid = row["id"]
        lock_path = self.home / "turn_locks" / f"{sid}.lock"
        with file_lock(lock_path, blocking=False) as locked:
            if not locked:
                raise RuntimeError("session busy: another turn is running")
            runtime, _reused = runtime_cache.get_runtime(
                session_id=sid, home=self.home, cwd=self.cwd, cfg=config)
            session = runtime.sessions.open(sid)
            thread = runtime.create_thread(session=session)
            thread.start()
            try:
                thread.submit(UserInput(text=str(text or "")))
                idle = thread.wait_idle(timeout=60)
                if not idle:
                    raise RuntimeError("turn timed out")
                reply = thread.log.last_assistant_text()
            finally:
                thread.stop(timeout=3)
        conversations.sync()
        return {"reply": reply, "session_id": thread.log.session_id}

    # -- HTTP -------------------------------------------------------------
    def _handler(self):
        console = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def _send(self, code: int, body: str, content_type: str = "application/json",
                      extra_headers: dict | None = None) -> None:
                data = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                for key, value in (extra_headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def _json(self, code: int, payload, extra_headers: dict | None = None) -> None:
                ctx = getattr(self, "_audit_ctx", None)
                if ctx and not getattr(self, "_audit_done", False):
                    identity, method, path = ctx
                    try:
                        console.audit.record(
                            user=str(identity.get("name") or ""),
                            role=str(identity.get("role") or ""),
                            method=method, path=path, status=code)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    self._audit_done = True
                self._send(code, json.dumps(payload, ensure_ascii=False),
                           extra_headers=extra_headers)

            def _guard_request(self) -> bool:
                host = self.headers.get("Host", "")
                hostname = (urlsplit("//" + host).hostname or "").lower() if host else ""
                allowed = {"127.0.0.1", "localhost", "::1", "0.0.0.0"}
                if console.host and console.host.lower() not in ("127.0.0.1", "localhost", "::1"):
                    allowed.add(console.host.lower())
                if host and hostname not in allowed:
                    self._json(403, {"error": "forbidden host"})
                    return False
                origin = self.headers.get("Origin")
                if origin:
                    origin_host = (urlsplit(origin).hostname or "").lower()
                    if origin_host not in allowed:
                        self._json(403, {"error": "forbidden origin"})
                        return False
                content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    length = 0
                if self.command in ("POST", "PUT", "PATCH") and length > 0 and content_type != "application/json":
                    self._json(415, {"error": "Content-Type must be application/json"})
                    return False
                return True

            def _identity(self):
                if not console.token and not console.require_auth and not console.users.has_users():
                    return {"name": "local", "role": "admin", "legacy": True}
                supplied = self.headers.get("X-Fish-Token") or ""
                if supplied:
                    if console.token and hmac.compare_digest(str(supplied), str(console.token)):
                        return {"name": "console", "role": "admin", "legacy": True}
                    user = console.users.verify_token(supplied)
                    if user is not None:
                        return user
                raw_cookie = self.headers.get("Cookie") or ""
                if raw_cookie:
                    cookie = SimpleCookie()
                    try:
                        cookie.load(raw_cookie)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        cookie = None
                    morsel = cookie.get("fish_console_session") if cookie is not None else None
                    value = morsel.value if morsel is not None else ""
                    if value:
                        secret = console.session_secret()
                        username = verify_session_cookie(secret, str(value))
                        if username == "console" and console.token and hmac.compare_digest(
                                str(value), str(console.session_value)):
                            return {"name": "console", "role": "admin", "legacy": True}
                        if username:
                            if username == "console":
                                return {"name": "console", "role": "admin", "legacy": True}
                            user = console.users.get(username)
                            if user is not None and user.get("enabled", True):
                                return user
                if not console.token and not console.require_auth:
                    return {"name": "local", "role": "admin", "legacy": True}
                return None

            def _authorized(self) -> bool:
                return self._identity() is not None

            def _begin_mutation(self, method: str, path: str, identity: dict) -> bool:
                allowed, reason = authorize(identity, method, path)
                if not allowed:
                    try:
                        console.audit.record(user=str(identity.get("name") or ""),
                                             role=str(identity.get("role") or ""),
                                             method=method, path=path, status=403,
                                             detail=reason)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    self._json(403, {"error": reason})
                    return False
                self._audit_ctx = (identity, method, path)
                self._audit_done = False
                return True

            def _body(self) -> dict:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(length, 2_000_000)) if length > 0 else b""
                self._raw_body = raw
                try:
                    data = json.loads(raw or b"{}")
                except ValueError:
                    return {}
                return data if isinstance(data, dict) else {}

            def _v1(self, method: str, path: str, query=None, body=None, identity=None) -> None:
                from . import desktop_api
                q = dict(query or {})
                device_token = self.headers.get("X-Fish-Device-Token")
                if device_token:
                    q["_device_token"] = [device_token]
                status, payload = desktop_api.dispatch(console, method, path[len("/api/v1"):],
                                                       q, body or {}, user=identity)
                self._json(status, payload)

            def _stream_run(self, job_id: str, since: int) -> None:
                from . import desktop_api

                if desktop_api._TURN_JOBS.get(job_id, home=console.home) is None:
                    self._json(404, {"error": f"unknown run: {job_id}"})
                    return
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    for chunk in desktop_api.run_event_stream(job_id, since, home=console.home):
                        self.wfile.write(chunk.encode("utf-8"))
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return

            def do_GET(self):  # noqa: N802
                if not self._guard_request():
                    return
                path = urlsplit(self.path).path
                query = parse_qs(urlsplit(self.path).query)
                identity = self._identity()
                authorized = identity is not None
                if path in ("/", "/index.html"):
                    if not authorized:
                        if console.token:
                            self._send(200, _LOGIN_HTML, "text/html; charset=utf-8")
                        else:
                            self._json(401, {"error": "unauthorized"})
                        return
                    self._send(200, _HTML, "text/html; charset=utf-8")
                    return
                if not authorized:
                    self._json(401, {"error": "unauthorized"})
                    return
                if path == "/api/v1/me":
                    self._json(200, {"user": identity.get("name"), "role": identity.get("role"),
                                     "legacy": bool(identity.get("legacy"))})
                    return
                if path.startswith("/api/v1/runs/") and path.endswith("/stream"):
                    job_id = path[len("/api/v1/runs/"):-len("/stream")].strip("/")
                    try:
                        since = int((query.get("since") or ["0"])[0])
                    except (TypeError, ValueError):
                        since = 0
                    self._stream_run(job_id, since)
                    return
                if path.startswith("/api/v1/"):
                    self._v1("GET", path, query, identity=identity)
                    return
                include_archived = str((query.get("all") or ["0"])[0]).lower() in ("1", "true", "yes")
                try:
                    if path == "/api/overview":
                        self._json(200, console.overview())
                        return
                    if path == "/api/sessions":
                        limit = int((query.get("limit") or ["50"])[0])
                        self._json(200, ConversationIndex(console.home).list(
                            include_archived=include_archived) [:limit])
                        return
                    if path == "/api/agents":
                        self._json(200, AgentStore(console.home).list())
                        return
                    if path == "/api/workspaces":
                        self._json(200, WorkspaceStore(console.home).list(
                            include_archived=include_archived))
                        return
                    if path == "/api/cron":
                        self._json(200, CronStore(console.home).jobs())
                        return
                    if path == "/api/skills":
                        self._json(200, SkillHub(console.home, console.cwd).library().list())
                        return
                    if path == "/api/plugins":
                        manager = PluginManager(console.home, cwd=str(console.cwd), config=console.config)
                        self._json(200, [{"name": name, "path": str(path_),
                                          "enabled": manager.enabled(name)}
                                         for name, path_ in manager.discover().items()])
                        return
                    if path == "/api/mcp":
                        manager = McpManager(console.config, cwd=str(console.cwd))
                        self._json(200, {"servers": manager.list_servers()})
                        return
                    if path == "/api/gateway":
                        routes_path = console.home / "gateway" / "sessions.json"
                        routes = {}
                        if routes_path.is_file():
                            try:
                                routes = json.loads(routes_path.read_text()).get("routes") or {}
                            except (OSError, ValueError):
                                routes = {}
                        self._json(200, {"routes": routes})
                        return
                    self._json(404, {"error": "not found"})
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                    self._json(500, {"error": f"{type(exc).__name__}: {exc}"})

            def do_POST(self):  # noqa: N802
                if not self._guard_request():
                    return
                path = urlsplit(self.path).path
                payload = self._body()
                if path.startswith("/webhook/inbound/"):
                    from .im import Gateway
                    platform = path[len("/webhook/inbound/"):].strip("/")
                    if platform == "feishu":
                        if payload.get("encrypt"):
                            self._json(400, {"error": "encrypted feishu webhook payloads are not supported"})
                            return
                        _gw = (console.config.get("gateway") or {}).get("platforms") or {}
                        _fc = _gw.get("feishu") if isinstance(_gw.get("feishu"), dict) else {}
                        _encrypt_key = str(_fc.get("encrypt_key") or "")
                        if _encrypt_key:
                            _ts = self.headers.get("X-Lark-Timestamp") or ""
                            _nonce = self.headers.get("X-Lark-Nonce") or ""
                            _sig = self.headers.get("X-Lark-Signature") or ""
                            _raw = getattr(self, "_raw_body", b"") or b""
                            _raw_text = _raw.decode("utf-8", "replace") if isinstance(_raw, (bytes, bytearray)) else str(_raw)
                            _expected = hashlib.sha256(
                                (_ts + _nonce + _encrypt_key + _raw_text).encode("utf-8")).hexdigest()
                            if not _sig or not hmac.compare_digest(_sig, _expected):
                                try:
                                    console.audit.record(user=f"webhook:{platform}", role="webhook",
                                                         method="POST", path=path, status=401,
                                                         action="webhook_inbound",
                                                         detail="invalid feishu signature")
                                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                                    pass
                                self._json(401, {"error": "invalid feishu signature"})
                                return
                    _hdr = payload.get("header")
                    header = _hdr if isinstance(_hdr, dict) else {}
                    auth_header = self.headers.get("Authorization") or ""
                    bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
                    token = (self.headers.get("X-Webhook-Token")
                             or str(payload.get("token") or "")
                             or str(header.get("token") or "")
                             or bearer)
                    try:
                        gateway = Gateway(console.home, config=console.config, cwd=str(console.cwd))
                        result = gateway.ingest_webhook(platform, payload, token=token)
                    except PermissionError as exc:
                        try:
                            console.audit.record(user=f"webhook:{platform}", role="webhook",
                                                 method="POST", path=path, status=401,
                                                 action="webhook_inbound", detail=str(exc))
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            pass
                        self._json(401, {"error": str(exc)})
                        return
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                        self._json(400, {"error": f"{type(exc).__name__}: {exc}"})
                        return
                    try:
                        console.audit.record(user=f"webhook:{platform}", role="webhook",
                                             method="POST", path=path, status=200,
                                             action="webhook_inbound")
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    self._json(200, result)
                    return
                if path == "/login":
                    if not console.token and not console.users.has_users():
                        self._json(400, {"error": "console does not require auth"})
                        return
                    supplied = str(payload.get("token") or "")
                    identity = None
                    if console.token and supplied and hmac.compare_digest(supplied, str(console.token)):
                        identity = {"name": "console", "role": "admin", "legacy": True}
                    elif supplied:
                        identity = console.users.verify_token(supplied)
                    if identity is None:
                        try:
                            console.audit.record(user="", role="", method="POST", path=path,
                                                 status=401, action="login_failed")
                        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                            pass
                        self._json(401, {"error": "unauthorized"})
                        return
                    secret = console.session_secret()
                    cookie_value = make_session_cookie(secret, str(identity["name"]))
                    cookie = (f"fish_console_session={cookie_value}; "
                              "HttpOnly; SameSite=Strict; Path=/")
                    try:
                        console.audit.record(user=str(identity["name"]), role=str(identity["role"]),
                                             method="POST", path=path, status=200, action="login")
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    self._json(200, {"ok": True, "user": identity["name"], "role": identity["role"]},
                               extra_headers={"Set-Cookie": cookie})
                    return
                identity = self._identity()
                if identity is None:
                    self._json(401, {"error": "unauthorized"})
                    return
                if not self._begin_mutation("POST", path, identity):
                    return
                if path.startswith("/api/v1/"):
                    self._v1("POST", path, parse_qs(urlsplit(self.path).query), payload,
                             identity=identity)
                    return
                try:
                    if path == "/api/chat":
                        self._json(200, console.chat(str(payload.get("text", "")),
                                                     payload.get("session_id")))
                        return
                    if path == "/api/sessions":
                        row = ConversationIndex(console.home).create(
                            source="desktop", title=payload.get("title"),
                            cwd=str(console.cwd), agent=payload.get("agent"),
                            workspace_id=payload.get("workspace_id"),
                            model=str(console.config.get("model", "mock-model")))
                        self._json(201, row)
                        return
                    if path == "/api/agents":
                        spec = AgentStore(console.home).create(
                            str(payload.get("name", "")),
                            description=str(payload.get("description", "")),
                            persona=str(payload.get("persona", "")),
                            model=payload.get("model"), provider=payload.get("provider"))
                        self._json(201, spec)
                        return
                    if path == "/api/workspaces":
                        ws = WorkspaceStore(console.home).create(
                            str(payload.get("name", "")),
                            payload.get("path") or str(console.cwd),
                            description=str(payload.get("description", "")))
                        self._json(201, ws)
                        return
                    self._json(404, {"error": "not found"})
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                    self._json(400, {"error": f"{type(exc).__name__}: {exc}"})

            def do_PUT(self):  # noqa: N802
                if not self._guard_request():
                    return
                path = urlsplit(self.path).path
                identity = self._identity()
                if identity is None:
                    self._json(401, {"error": "unauthorized"})
                    return
                if not self._begin_mutation("PUT", path, identity):
                    return
                payload = self._body()
                if path.startswith("/api/v1/"):
                    self._v1("PUT", path, parse_qs(urlsplit(self.path).query), payload,
                             identity=identity)
                    return
                self._json(404, {"error": "not found"})

            def do_DELETE(self):  # noqa: N802
                if not self._guard_request():
                    return
                path = urlsplit(self.path).path
                identity = self._identity()
                if identity is None:
                    self._json(401, {"error": "unauthorized"})
                    return
                if not self._begin_mutation("DELETE", path, identity):
                    return
                if path.startswith("/api/v1/"):
                    self._v1("DELETE", path, parse_qs(urlsplit(self.path).query), {},
                             identity=identity)
                    return
                self._json(404, {"error": "not found"})

        return Handler

    def start(self, host: str | None = None, port: int | None = None) -> int:
        if host is not None:
            self.host = host
        if port is not None:
            self.port = int(port)
        if self.host not in ("127.0.0.1", "localhost", "::1") and not self.token:
            raise ValueError("non-loopback console binding requires an explicit token "
                             "(ConsoleServer token=... / fish desktop --token ...)")
        self.httpd = ThreadingHTTPServer((self.host, self.port), self._handler())
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       name=f"fish-console-{self.port}", daemon=True)
        self.thread.start()
        return self.port

    def stop(self) -> None:
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            finally:
                self.httpd = None
        if self.thread is not None:
            self.thread.join(timeout=2)
            self.thread = None

    def serve_forever(self) -> None:
        self.start()
        assert self.thread is not None
        self.thread.join()
