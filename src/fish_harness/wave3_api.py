"""Wave 3 desktop API helpers: worktrees/reviews, connectors, creator drafts,
MCP import, plugin discover index."""
from __future__ import annotations

import ipaddress
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import settings

def _git_cmd(args, cwd, timeout=20.0):
    return subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True,
                          text=True, timeout=timeout)


def _worktrees(console, home, query, method, segs, body):
    cwd = pathlib.Path(console.cwd)
    if method == "GET":
        try:
            res = _git_cmd(["worktree", "list", "--porcelain"], cwd)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return 200, {"worktrees": [], "error": f"git failed: {exc}"}
        if res.returncode != 0:
            return 200, {"worktrees": [], "error": (res.stderr or res.stdout).strip()[:400]}
        items = []
        current = {}
        for line in res.stdout.splitlines():
            if not line.strip():
                if current:
                    items.append(current)
                    current = {}
                continue
            if line.startswith("worktree "):
                current["path"] = line[len("worktree "):].strip()
            elif line.startswith("branch "):
                current["branch"] = line[len("branch "):].strip().replace("refs/heads/", "")
            elif line.startswith("HEAD "):
                current["head"] = line[len("HEAD "):].strip()
            elif line.startswith("detached"):
                current["branch"] = "(detached)"
        if current:
            items.append(current)
        return 200, {"worktrees": items, "count": len(items)}
    if method == "POST":
        branch = str(body.get("branch") or "").strip()
        path_value = str(body.get("path") or "").strip()
        if not branch or not path_value:
            return 400, {"error": "branch and path are required"}
        if (not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,79}$", branch)
                or ".." in branch or branch.endswith("/")):
            return 400, {"error": f"invalid branch name: {branch!r}"}
        tried = pathlib.Path(path_value).expanduser()
        if not tried.is_absolute():
            tried = cwd.parent / tried
        path_obj = tried.resolve()
        allowed_root = cwd.parent.resolve()
        try:
            path_obj.relative_to(allowed_root)
        except ValueError:
            return 400, {"error": "worktree path must stay inside the repository parent directory"}
        if path_obj == cwd.resolve():
            return 400, {"error": "worktree path cannot be the repository itself"}
        path_obj.parent.mkdir(parents=True, exist_ok=True)
        try:
            res = _git_cmd(["worktree", "add", "-b", branch, "--", str(path_obj), "HEAD"], cwd)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return 400, {"error": f"git worktree failed: {exc}"}
        if res.returncode != 0:
            return 400, {"error": (res.stderr or res.stdout).strip()[:600]}
        return 201, {"path": str(path_obj), "branch": branch, "ok": True}
    if method == "DELETE":
        path_value = str(query.get("path") or body.get("path") or "").strip()
        if not path_value:
            return 400, {"error": "path is required"}
        tried = pathlib.Path(path_value).expanduser()
        if not tried.is_absolute():
            tried = cwd.parent / tried
        resolved = tried.resolve()
        try:
            resolved.relative_to(cwd.parent.resolve())
        except ValueError:
            return 400, {"error": "worktree path must stay inside the repository parent directory"}
        path_value = str(resolved)
        try:
            res = _git_cmd(["worktree", "remove", "--force", "--", path_value], cwd)
            _git_cmd(["worktree", "prune"], cwd)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            return 400, {"error": f"git worktree failed: {exc}"}
        if res.returncode != 0:
            return 400, {"error": (res.stderr or res.stdout).strip()[:600]}
        return 200, {"ok": True, "removed": path_value}
    return 405, {"error": "method not allowed"}


def _reviews(console, home, query, method, segs, body):
    if method != "GET":
        return 405, {"error": "method not allowed"}
    gh = shutil.which("gh")
    glab = shutil.which("glab")
    provider = "gh" if gh else ("glab" if glab else "")
    items = []
    error = ""
    cwd = str(console.cwd)
    if provider == "gh":
        try:
            res = subprocess.run([gh, "pr", "list", "--json",
                                  "number,title,state,url,headRefName,author", "--limit", "20"],
                                 cwd=cwd, capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                data = json.loads(res.stdout or "[]")
                for row in data if isinstance(data, list) else []:
                    items.append({"id": str(row.get("number") or ""),
                                  "title": row.get("title") or "",
                                  "state": row.get("state") or "",
                                  "url": row.get("url") or "",
                                  "branch": row.get("headRefName") or "",
                                  "provider": "gh", "kind": "pull_request"})
            else:
                error = (res.stderr or res.stdout).strip()[:400]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            error = f"{type(exc).__name__}: {exc}"
    elif provider == "glab":
        try:
            res = subprocess.run([glab, "mr", "list", "-F", "json"], cwd=cwd,
                                 capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                data = json.loads(res.stdout or "[]")
                for row in data if isinstance(data, list) else []:
                    items.append({"id": str(row.get("iid") or row.get("id") or ""),
                                  "title": row.get("title") or "",
                                  "state": row.get("state") or "",
                                  "url": row.get("web_url") or "",
                                  "branch": row.get("source_branch") or "",
                                  "provider": "glab", "kind": "merge_request"})
            else:
                error = (res.stderr or res.stdout).strip()[:400]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            error = f"{type(exc).__name__}: {exc}"
    else:
        error = "gh/glab CLI not installed"
    return 200, {"provider": provider, "available": bool(provider) and not error and bool(items),
                 "installed": bool(provider), "items": items, "count": len(items), "error": error}



_OAUTH_DEFAULT_AUTH = {
    "linear": "https://linear.app/oauth/authorize",
    "notion": "https://api.notion.com/v1/oauth/authorize",
    "tencent_docs": "https://docs.qq.com/oauth/v2/authorize",
    "tencent_meeting": "https://meeting.tencent.com/oauth/authorize",
}


def _oauth_state_path(home) -> pathlib.Path:
    return pathlib.Path(home) / "oauth_pending.json"


def _oauth_load_pending(home) -> dict:
    path = _oauth_state_path(home)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _oauth_save_pending(home, data: dict) -> None:
    path = _oauth_state_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _oauth_env(cid: str, suffix: str, default: str = "") -> str:
    return os.environ.get(f"FISH_OAUTH_{cid.upper()}_{suffix}", default).strip()


def _oauth_start(home, cid: str):
    client_id = _oauth_env(cid, "CLIENT_ID")
    auth_url = _oauth_env(cid, "AUTH_URL", _OAUTH_DEFAULT_AUTH.get(cid, ""))
    redirect_uri = _oauth_env(cid, "REDIRECT_URI", "http://127.0.0.1:8765/oauth/callback")
    scopes = _oauth_env(cid, "SCOPES", "read")
    missing = []
    if not client_id:
        missing.append(f"FISH_OAUTH_{cid.upper()}_CLIENT_ID")
    if not auth_url:
        missing.append(f"FISH_OAUTH_{cid.upper()}_AUTH_URL")
    if missing:
        return 400, {"error": "oauth client is not configured", "missing": missing}
    state = secrets.token_urlsafe(24)
    pending = _oauth_load_pending(home)
    now = time.time()
    pending = {k: v for k, v in pending.items()
               if isinstance(v, dict) and float(v.get("expires_at", 0)) >= now}
    pending[state] = {"connector": cid, "redirect_uri": redirect_uri,
                      "created_at": datetime.now(timezone.utc).isoformat(),
                      "expires_at": now + 600}
    _oauth_save_pending(home, pending)
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
    }
    if scopes:
        params["scope"] = scopes
    url = auth_url + ("&" if "?" in auth_url else "?") + urllib.parse.urlencode(params)
    return 200, {"connector": cid, "authorization_url": url, "state": state,
                 "expires_in": 600, "redirect_uri": redirect_uri}


def _oauth_callback(home, cid: str, body: dict):
    code = str(body.get("code") or "").strip()
    state = str(body.get("state") or "").strip()
    if not code or not state:
        return 400, {"error": "code and state are required"}
    pending = _oauth_load_pending(home)
    entry = pending.pop(state, None)
    if not isinstance(entry, dict) or entry.get("connector") != cid:
        _oauth_save_pending(home, pending)
        return 400, {"error": "invalid or expired oauth state"}
    _oauth_save_pending(home, pending)
    if float(entry.get("expires_at", 0)) < time.time():
        return 400, {"error": "oauth state expired"}
    client_id = _oauth_env(cid, "CLIENT_ID")
    client_secret = _oauth_env(cid, "CLIENT_SECRET")
    token_url = _oauth_env(cid, "TOKEN_URL")
    missing = []
    if not client_id:
        missing.append(f"FISH_OAUTH_{cid.upper()}_CLIENT_ID")
    if not client_secret:
        missing.append(f"FISH_OAUTH_{cid.upper()}_CLIENT_SECRET")
    if not token_url:
        missing.append(f"FISH_OAUTH_{cid.upper()}_TOKEN_URL")
    if missing:
        return 400, {"error": "oauth client is not configured", "missing": missing}
    form = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": entry.get("redirect_uri") or "",
        "client_id": client_id, "client_secret": client_secret,
    }).encode("utf-8")
    request = urllib.request.Request(
        token_url, data=form, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
        return 400, {"error": f"oauth token exchange failed: {exc}"}
    if not isinstance(payload, dict) or not payload.get("access_token"):
        return 400, {"error": "oauth provider did not return an access token"}
    target = pathlib.Path(home) / "connections" / f"{cid}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "connector": cid,
        "access_token": str(payload.get("access_token")),
        "refresh_token": str(payload.get("refresh_token") or ""),
        "token_type": str(payload.get("token_type") or "bearer"),
        "scope": str(payload.get("scope") or ""),
        "expires_in": payload.get("expires_in"),
        "connected_at": datetime.now(timezone.utc).isoformat(),
    }
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    data = settings.load_home_config(home)
    state_map = data.get("connectors") if isinstance(data.get("connectors"), dict) else {}
    state_map[cid] = {"enabled": True, "connected": True,
                      "updated_at": datetime.now(timezone.utc).isoformat()}
    data["connectors"] = state_map
    settings.save_home_config(home, data)
    return 200, {"ok": True, "connected": True, "connector": cid, "token_saved": True,
                 "token_type": record["token_type"], "scope": record["scope"]}


def _connectors(console, home, query, method, segs, body):
    catalog = [
        {"id": "linear", "name": "Linear", "description": "Linear issues 与项目", "auth": "oauth"},
        {"id": "notion", "name": "Notion", "description": "Notion 页面与数据库", "auth": "oauth"},
        {"id": "feishu", "name": "飞书 / Lark", "description": "飞书文档与消息", "auth": "token"},
        {"id": "wecom", "name": "企业微信", "description": "企业微信应用与机器人", "auth": "token"},
        {"id": "tencent_docs", "name": "腾讯文档", "description": "腾讯文档协作", "auth": "oauth"},
        {"id": "tencent_meeting", "name": "腾讯会议", "description": "腾讯会议预约与纪要", "auth": "oauth"},
        {"id": "dingtalk", "name": "钉钉", "description": "钉钉机器人与审批", "auth": "token"},
    ]
    data = settings.load_home_config(home)
    state = data.get("connectors") if isinstance(data.get("connectors"), dict) else {}

    def decorated():
        out = []
        for item in catalog:
            row = dict(item)
            row["enabled"] = bool((state.get(item["id"]) or {}).get("enabled"))
            token_path = pathlib.Path(home) / "connections" / f"{item['id']}.json"
            row["connected"] = token_path.is_file()
            out.append(row)
        return out

    if method == "GET" and len(segs) == 1:
        return 200, {"connectors": decorated(), "count": len(catalog)}
    if len(segs) == 4 and segs[2] == "oauth":
        cid = segs[1]
        if cid not in {item["id"] for item in catalog}:
            raise KeyError(f"unknown connector: {cid}")
        if segs[3] == "start" and method in ("GET", "POST"):
            return _oauth_start(home, cid)
        if segs[3] == "callback" and method == "POST":
            return _oauth_callback(home, cid, body)
        return 405, {"error": "method not allowed"}
    if len(segs) == 2:
        cid = segs[1]
        if cid not in {item["id"] for item in catalog}:
            raise KeyError(f"unknown connector: {cid}")
        if method == "GET":
            return 200, next(item for item in decorated() if item["id"] == cid)
        if method in ("POST", "PUT"):
            enabled = body.get("enabled")
            state[cid] = {"enabled": bool(enabled) if isinstance(enabled, bool) else True,
                          "updated_at": datetime.now(timezone.utc).isoformat()}
            data["connectors"] = state
            settings.save_home_config(home, data)
            return 200, next(item for item in decorated() if item["id"] == cid)
    return None


def _creator(console, home, query, method, segs, body):
    if method != "POST" or len(segs) != 2 or segs[1] not in ("draft", "save"):
        return None
    from .skills import render_skill
    kind = str(body.get("kind") or "skill").strip().lower()
    name = str(body.get("name") or "").strip().lower()
    if not re.match(r"^[a-z0-9][a-z0-9_-]{0,63}$", name):
        return 400, {"error": f"invalid name: {name!r}"}
    description = str(body.get("description") or "").strip() or "Created in creator mode"
    instructions = str(body.get("instructions") or "").strip() or description
    files = {}
    if kind == "skill":
        files["SKILL.md"] = render_skill(name, description,
            "# " + name + "\n\n" + instructions + "\n")
    elif kind == "plugin":
        quoted = json.dumps(description, ensure_ascii=False)
        files["plugin.yaml"] = (f"name: {name}\nversion: 1.0.0\ndescription: {quoted}\n"
                                "kind: standalone\n")
        files["__init__.py"] = ("def register(ctx):\n"
                                f"    {quoted}\n"
                                "    return None\n")
    else:
        return 400, {"error": "kind must be skill or plugin"}
    if segs[1] == "draft":
        return 200, {"kind": kind, "name": name, "description": description,
                     "files": files, "written": False}
    if kind == "skill":
        from .skillhub import SkillHub
        hub = SkillHub(home, console.cwd)
        record = hub.create_skill(name, description,
            "# " + name + "\n\n" + instructions + "\n")
        return 201, {"kind": kind, "name": name, "written": True, "record": record,
                     "files": files}
    target = pathlib.Path(home) / "plugins" / name
    target.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        (target / rel).write_text(text, encoding="utf-8")
    return 201, {"kind": kind, "name": name, "written": True, "path": str(target),
                 "files": files}


def mcp_import(home, body):
    source = str(body.get("source") or "claude").strip().lower()
    path_value = str(body.get("path") or "").strip()
    if not path_value:
        home_dir = pathlib.Path.home()
        if source == "claude":
            path_value = str(home_dir / ".claude.json")
        elif source in ("codex", "claude-code"):
            path_value = str(home_dir / ".codex" / "config.json")
        else:
            return 400, {"error": f"unsupported import source: {source}"}
    path_obj = pathlib.Path(path_value).expanduser()
    if not path_obj.is_file():
        return 400, {"error": f"config not found: {path_obj}"}
    from .permissions import is_sensitive_path
    if is_sensitive_path(path_obj, pathlib.Path(home)) or is_sensitive_path(path_obj):
        return 400, {"error": "refusing to import from a sensitive path"}
    try:
        if path_obj.stat().st_size > 1_000_000:
            return 400, {"error": "config file too large (max 1 MB)"}
    except OSError as exc:
        return 400, {"error": f"cannot stat config: {exc}"}
    if path_obj.suffix.lower() not in (".json",):
        return 400, {"error": "only JSON MCP configs are supported"}
    try:
        raw = json.loads(path_obj.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return 400, {"error": f"cannot parse config: {exc}"}
    servers_in = raw.get("mcpServers") or raw.get("mcp_servers") or {}
    if not isinstance(servers_in, dict):
        return 400, {"error": "config has no mcpServers object"}
    data = settings.load_home_config(home)
    servers = data.setdefault("mcp_servers", {})
    imported, skipped = [], []
    for name, spec in servers_in.items():
        if not isinstance(spec, dict):
            skipped.append(str(name))
            continue
        entry = {"enabled": True}
        if spec.get("command"):
            entry["command"] = spec["command"]
            entry["args"] = list(spec.get("args") or [])
            if isinstance(spec.get("env"), dict):
                entry["env"] = spec["env"]
        elif spec.get("url"):
            entry["url"] = spec["url"]
            if isinstance(spec.get("headers"), dict):
                entry["headers"] = spec["headers"]
        else:
            skipped.append(str(name))
            continue
        for key in ("trust", "timeout"):
            if spec.get(key) is not None:
                entry[key] = spec[key]
        servers[str(name)] = entry
        imported.append(str(name))
    settings.save_home_config(home, data)
    return 200, {"imported": imported, "skipped": skipped, "source": source,
                 "path": str(path_obj), "count": len(imported)}


def _validate_index_url(location: str) -> str | None:
    """Return an error message when an index URL targets loopback/private networks."""
    try:
        parsed = urllib.parse.urlsplit(location)
    except ValueError as exc:
        return f"invalid index URL: {exc}"
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "index URL must be http(s) with a hostname"
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return "index URL must not target loopback/private hosts"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if (ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved
            or ip.is_multicast or ip.is_unspecified):
        return "index URL must not target loopback/private hosts"
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("index redirects are not allowed")


def _plugin_indexes_path(home):
    return pathlib.Path(home) / "plugin_indexes.json"


def _load_indexes(home):
    path = _plugin_indexes_path(home)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_indexes(home, data):
    path = _plugin_indexes_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def plugin_indexes(home, query, method, segs, body):
    data = _load_indexes(home)
    if method == "GET" and len(segs) == 2:
        return 200, {"indexes": data}
    if method == "POST" and len(segs) == 2:
        name = str(body.get("name") or "").strip()
        location = str(body.get("location") or "").strip()
        if not name or not location:
            return 400, {"error": "name and location are required"}
        if not (location.startswith("http://") or location.startswith("https://")):
            loc = pathlib.Path(location).expanduser()
            if not loc.is_absolute():
                loc = pathlib.Path.cwd() / loc
            if not loc.exists():
                return 400, {"error": f"index not found: {location}"}
            location = str(loc.resolve())
            kind = "local"
        else:
            problem = _validate_index_url(location)
            if problem:
                return 400, {"error": problem}
            kind = "http"
        data[name] = {"location": location, "kind": kind}
        _save_indexes(home, data)
        return 200, {"indexes": data, "added": name}
    if method == "DELETE" and len(segs) == 3:
        name = segs[2]
        if name not in data:
            raise KeyError(f"unknown index: {name}")
        data.pop(name, None)
        _save_indexes(home, data)
        return 200, {"removed": name}
    return None


def _read_index_entry(entry):
    location = entry.get("location") or ""
    if entry.get("kind") == "http" or location.startswith("http"):
        problem = _validate_index_url(location)
        if problem:
            raise ValueError(problem)
        request = urllib.request.Request(location, headers={"User-Agent": "fish_harness"})
        opener = urllib.request.build_opener(_NoRedirect)
        with opener.open(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    path = pathlib.Path(location)
    if path.stat().st_size > 2_000_000:
        raise ValueError("plugin index too large")
    return json.loads(path.read_text(encoding="utf-8"))


def discover_plugins(home, query, body):
    q = str(query.get("q") or query.get("query") or "").strip().lower()
    indexes = _load_indexes(home)
    results = []
    errors = {}
    for idx_name, entry in indexes.items():
        try:
            data = _read_index_entry(entry)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            errors[idx_name] = str(exc)[:200]
            continue
        items = data.get("plugins") if isinstance(data, dict) else None
        for item in items or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            title = str(item.get("title") or name)
            desc = str(item.get("description") or "")
            keywords = item.get("keywords") or []
            haystack = " ".join([name, title, desc] + [str(k) for k in keywords]).lower()
            if q and q not in haystack:
                continue
            versions = item.get("versions") or []
            version = ""
            source = None
            if versions and isinstance(versions[0], dict):
                version = str(versions[0].get("version") or "")
                source = versions[0].get("source")
            results.append({"name": name, "title": title, "description": desc,
                            "version": version, "source": source, "index": idx_name})
    return 200, {"plugins": results, "count": len(results), "errors": errors}


def install_discovered_plugin(console, home, body):
    name = str(body.get("name") or "").strip()
    if not name:
        return 400, {"error": "name is required"}
    found = discover_plugins(home, {"q": name}, {})[1].get("plugins", [])
    item = next((row for row in found if row.get("name") == name), None)
    if item is None:
        raise KeyError(f"plugin not found in indexes: {name}")
    source = body.get("source") or item.get("source") or {}
    if isinstance(source, dict):
        if source.get("type") == "local" or source.get("path"):
            install_source = str(source.get("path") or "")
        elif source.get("url"):
            install_source = str(source.get("url"))
        else:
            return 400, {"error": "unsupported index source"}
    else:
        install_source = str(source)
    from .pluginsys import PluginManager
    from .desktop_api import effective_config
    manager = PluginManager(home, cwd=str(console.cwd), config=effective_config(console, home))
    record = manager.install(install_source, name=name, force=bool(body.get("force")))
    return 201, record
