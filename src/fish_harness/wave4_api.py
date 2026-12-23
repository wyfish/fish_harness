"""Wave 4 desktop API helpers: opt-in CUA guard, voice hooks, remote pairing."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from . import settings
from .permissions import validate_outbound_url

_ALLOWED_KEY_ENV_RE = re.compile(r"^(?:[A-Z][A-Z0-9_]*_API_KEY|FISH_VOICE_[A-Z0-9_]+)$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cua_helper_path() -> str:
    explicit = os.environ.get("FISH_CUA_NATIVE_HELPER", "").strip()
    if explicit and pathlib.Path(explicit).is_file() and os.access(explicit, os.X_OK):
        return explicit
    return shutil.which("fish-cua-helper") or ""


def _cua_check_permissions(helper: str) -> dict:
    if not helper:
        return {"accessibility": False, "screen_recording": False, "known": False}
    try:
        res = subprocess.run([helper, "check"], capture_output=True, text=True, timeout=10)
        payload = json.loads((res.stdout or "{}").strip() or "{}")
        if not isinstance(payload, dict):
            payload = {}
        return {"accessibility": bool(payload.get("accessibility")),
                "screen_recording": bool(payload.get("screen_recording")),
                "known": True}
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
        return {"accessibility": False, "screen_recording": False,
                "known": False, "error": str(exc)[:200]}


def _cua_audit(home, row: dict) -> None:
    path = pathlib.Path(home) / "cua_audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _cua_state(home) -> dict:
    data = settings.load_home_config(home)
    raw = data.get("cua") if isinstance(data.get("cua"), dict) else {}
    prefs = raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {}
    helper = _cua_helper_path()
    permissions = _cua_check_permissions(helper)
    return {
        "enabled": bool(raw.get("enabled")),
        "preferences": {
            "show_previews": bool(prefs.get("show_previews", True)),
            "show_animations": bool(prefs.get("show_animations", True)),
            "allow_system_input": bool(prefs.get("allow_system_input", False)),
        },
        "saved_apps": [item for item in (raw.get("saved_apps") or []) if isinstance(item, dict)],
        "native_helper": bool(helper),
        "helper_available": bool(helper),
        "permissions": permissions,
        "note": "Opt-in only. Per-app approval and system-input consent are required; real actions go through the native helper and are audited.",
    }


def _save_cua(home, state: dict) -> None:
    data = settings.load_home_config(home)
    data["cua"] = {
        "enabled": bool(state.get("enabled")),
        "preferences": state.get("preferences") or {},
        "saved_apps": state.get("saved_apps") or [],
    }
    settings.save_home_config(home, data)


def cua(console, home, query, method, segs, body):
    state = _cua_state(home)
    action = segs[1] if len(segs) > 1 else ""
    if method == "GET" and action == "status":
        return 200, state
    if method == "POST" and action == "config":
        if "enabled" in body:
            state["enabled"] = bool(body.get("enabled"))
        prefs = body.get("preferences") if isinstance(body.get("preferences"), dict) else body
        for key in ("show_previews", "show_animations", "allow_system_input"):
            if key in prefs:
                state["preferences"][key] = bool(prefs.get(key))
        _save_cua(home, state)
        return 200, _cua_state(home)
    if action == "permissions":
        if method in ("POST", "PUT"):
            app = str(body.get("app") or "").strip()
            if not app:
                return 400, {"error": "app is required"}
            allowed = bool(body.get("allowed", True))
            saved = [item for item in state["saved_apps"] if item.get("app") != app]
            if allowed:
                saved.append({"app": app, "allowed": True, "updated_at": _now()})
            state["saved_apps"] = saved
            _save_cua(home, state)
            return 200, state
        if method == "DELETE":
            state["saved_apps"] = []
            _save_cua(home, state)
            return 200, state
    if method == "POST" and action in ("plan", "act"):
        if not state["enabled"]:
            return 403, {"error": "computer use is disabled (opt-in required)"}
        app = str(body.get("app") or "").strip()
        allowed = any(item.get("app") == app and item.get("allowed")
                      for item in state["saved_apps"])
        task = str(body.get("task") or body.get("action") or "").strip()
        if not task:
            return 400, {"error": "task/action is required"}
        if action == "plan":
            steps = [{"step": 1, "kind": "observe", "app": app, "description": "capture window preview"},
                     {"step": 2, "kind": "act", "app": app, "description": task}]
            return 200, {"task": task, "app": app, "app_allowed": allowed,
                         "requires_approval": (not allowed) or not state["preferences"]["allow_system_input"],
                         "steps": steps, "dry_run": True,
                         "permissions_required": ["accessibility", "screen_recording"]}
        if not allowed:
            return 403, {"error": f"app is not approved for computer use: {app}"}
        dry_run = body.get("dry_run", True)
        if dry_run:
            return 200, {"ok": True, "dry_run": True, "action": task, "app": app,
                         "message": "dry-run only; no OS input was sent"}
        if not state["preferences"].get("allow_system_input"):
            return 403, {"error": "system mouse/keyboard input is not allowed in CUA preferences"}
        helper = _cua_helper_path()
        if not helper:
            return 501, {"error": "native CUA helper is not configured; only dry-run is available"}
        payload = {"action": action if action == "act" and isinstance(body.get("intent"), str) else str(body.get("intent") or task),
                   "app": app, "target": body.get("target"), "text": body.get("text"),
                   "key": body.get("key")}
        if task and payload["action"] in ("click", "type", "key", "activate", "move"):
            payload["action"] = task
        try:
            res = subprocess.run([helper, "act"], input=json.dumps(payload, ensure_ascii=False),
                                 capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
            _cua_audit(home, {"ts": _now(), "app": app, "action": payload["action"],
                              "ok": False, "error": f"helper launch failed: {exc}"})
            return 502, {"error": f"native CUA helper failed to launch: {exc}"}
        try:
            result = json.loads((res.stdout or "{}").strip() or "{}")
        except ValueError:
            result = {"ok": False, "error": (res.stdout or res.stderr or "invalid helper output")[:300]}
        ok = res.returncode == 0 and isinstance(result, dict) and bool(result.get("ok"))
        _cua_audit(home, {"ts": _now(), "app": app, "action": payload["action"],
                          "target": payload.get("target"), "ok": ok,
                          "returncode": res.returncode,
                          "result": result if isinstance(result, dict) else str(result)[:300]})
        if not ok:
            return 502, {"ok": False, "error": (result or {}).get("error", "native helper failed")}
        return 200, {"ok": True, "executed": True, "dry_run": False, "app": app,
                     "action": payload["action"], "helper_result": result}
    return None


def _voice_state(home) -> dict:
    data = settings.load_home_config(home)
    raw = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    return {
        "input_enabled": bool(raw.get("input_enabled")),
        "output_enabled": bool(raw.get("output_enabled")),
        "provider": str(raw.get("provider") or "command"),
        "base_url": str(raw.get("base_url") or ""),
        "model": str(raw.get("model") or "whisper-1"),
        "tts_model": str(raw.get("tts_model") or "tts-1"),
        "voice": str(raw.get("voice") or "alloy"),
        "api_key_env": str(raw.get("api_key_env") or ""),
    }


def _save_voice(home, state: dict) -> None:
    data = settings.load_home_config(home)
    data["voice"] = {key: state.get(key) for key in (
        "input_enabled", "output_enabled", "provider", "base_url", "model",
        "tts_model", "voice", "api_key_env")}
    settings.save_home_config(home, data)


def _voice_key(state: dict) -> str:
    name = str(state.get("api_key_env") or "")
    if not name or not _ALLOWED_KEY_ENV_RE.match(name):
        return ""
    return os.environ.get(name, "")


def _voice_openai_transcribe(state: dict, raw: bytes, filename: str) -> tuple[int, dict]:
    base = str(state.get("base_url") or "").rstrip("/")
    key = _voice_key(state)
    if not base:
        return 400, {"error": "voice.base_url is required for openai provider"}
    try:
        validate_outbound_url(base)
    except ValueError as exc:
        return 400, {"error": f"voice.base_url invalid: {exc}"}
    if not key:
        return 400, {"error": "voice provider api key env is not configured"}
    boundary = "----multipart/form-data-fishvoice" + secrets.token_hex(8)
    filename = pathlib.Path(filename).name or "audio.wav"
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{state.get('model') or 'whisper-1'}\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\nContent-Type: audio/wav\r\n\r\n".encode() + raw + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    request = urllib.request.Request(
        base + "/audio/transcriptions", data=b"".join(parts), method="POST",
        headers={"Authorization": "Bearer " + key,
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
        return 502, {"error": f"voice transcription provider failed: {exc}"}
    if not isinstance(payload, dict):
        return 502, {"error": "voice transcription provider returned invalid response"}
    return 200, {"text": str(payload.get("text") or "").strip(), "provider": "openai"}


def _voice_openai_speak(home, state: dict, text: str) -> tuple[int, dict]:
    base = str(state.get("base_url") or "").rstrip("/")
    key = _voice_key(state)
    if not base:
        return 400, {"error": "voice.base_url is required for openai provider"}
    try:
        validate_outbound_url(base)
    except ValueError as exc:
        return 400, {"error": f"voice.base_url invalid: {exc}"}
    if not key:
        return 400, {"error": "voice provider api key env is not configured"}
    payload = json.dumps({"model": state.get("tts_model") or "tts-1", "input": text,
                          "voice": state.get("voice") or "alloy",
                          "response_format": "mp3"}).encode("utf-8")
    request = urllib.request.Request(
        base + "/audio/speech", data=payload, method="POST",
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            audio = response.read()
    except (OSError, ValueError, TypeError, RuntimeError, TimeoutError, AttributeError) as exc:
        return 502, {"error": f"voice synthesis provider failed: {exc}"}
    work_dir = pathlib.Path(home) / "voice"
    work_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(audio + text.encode("utf-8")).hexdigest()[:12]
    path = work_dir / f"tts-{digest}.mp3"
    path.write_bytes(audio)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return 200, {"ok": True, "provider": "openai", "audio_path": str(path),
                 "characters": len(text)}


def voice(console, home, query, method, segs, body):
    state = _voice_state(home)
    action = segs[1] if len(segs) > 1 else ""
    if method == "GET" and action == "config":
        return 200, state
    if method == "POST" and action == "config":
        for key in ("input_enabled", "output_enabled"):
            if key in body:
                state[key] = bool(body.get(key))
        provider = str(body.get("provider") or state.get("provider") or "command").strip().lower()
        if provider not in ("command", "openai"):
            return 400, {"error": "voice provider must be 'command' or 'openai'"}
        state["provider"] = provider
        for key in ("base_url", "model", "tts_model", "voice", "api_key_env"):
            if key in body:
                state[key] = str(body.get(key) or "")
        if state.get("base_url"):
            try:
                validate_outbound_url(state["base_url"])
            except ValueError as exc:
                return 400, {"error": f"voice.base_url invalid: {exc}"}
        key_env = str(state.get("api_key_env") or "").strip()
        if key_env and not _ALLOWED_KEY_ENV_RE.match(key_env):
            return 400, {"error": "voice.api_key_env must name an *_API_KEY environment variable"}
        _save_voice(home, state)
        return 200, _voice_state(home)
    if method == "POST" and action == "transcribe":
        if not state["input_enabled"]:
            return 403, {"error": "voice input is disabled in config"}
        encoded = body.get("audio_base64")
        if not encoded:
            return 400, {"error": "audio_base64 is required"}
        try:
            raw = base64.b64decode(str(encoded))
        except (ValueError, TypeError, KeyError, UnicodeError, OSError) as exc:
            return 400, {"error": f"invalid audio_base64: {exc}"}
        if state.get("provider") == "openai":
            return _voice_openai_transcribe(state, raw, str(body.get("filename") or "audio.wav"))
        command = os.environ.get("FISH_VOICE_TRANSCRIBE_CMD", "").strip()
        if not command:
            return 400, {"error": "FISH_VOICE_TRANSCRIBE_CMD is not configured"}
        work_dir = pathlib.Path(home) / "voice"
        work_dir.mkdir(parents=True, exist_ok=True)
        suffix = pathlib.Path(str(body.get("filename") or "audio.wav")).suffix or ".wav"
        fd, temp_name = tempfile.mkstemp(prefix="voice-", suffix=suffix, dir=str(work_dir))
        temp_path = pathlib.Path(temp_name)
        try:
            os.write(fd, raw)
            os.close(fd)
            res = subprocess.run([command, str(temp_path)], capture_output=True,
                                 text=True, timeout=60)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
            return 500, {"error": f"voice transcription failed: {exc}"}
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        if res.returncode != 0:
            return 500, {"error": f"transcribe command failed: {(res.stderr or res.stdout)[:300]}"}
        return 200, {"text": (res.stdout or "").strip(), "provider": "command"}
    if method == "POST" and action == "speak":
        if not state["output_enabled"]:
            return 403, {"error": "voice output is disabled in config"}
        text = str(body.get("text") or "").strip()
        if not text:
            return 400, {"error": "text is required"}
        if state.get("provider") == "openai":
            return _voice_openai_speak(home, state, text)
        command = os.environ.get("FISH_VOICE_TTS_CMD", "").strip()
        if not command:
            default_say = shutil.which("say")
            if default_say:
                command = default_say
            else:
                return 400, {"error": "FISH_VOICE_TTS_CMD is not configured"}
        try:
            res = subprocess.run([command, text], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
            return 500, {"error": f"voice synthesis failed: {exc}"}
        if res.returncode != 0:
            return 500, {"error": f"tts command failed: {(res.stderr or res.stdout)[:300]}"}
        return 200, {"ok": True, "provider": "command" if os.environ.get("FISH_VOICE_TTS_CMD") else "system",
                     "characters": len(text)}
    return None


def _remote_path(home) -> pathlib.Path:
    return pathlib.Path(home) / "remote_devices.json"


def _remote_load(home) -> dict:
    path = _remote_path(home)
    if not path.is_file():
        return {"pending": {}, "devices": []}
    try:
        data = __import__("json").loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
        return {"pending": {}, "devices": []}
    data.setdefault("pending", {})
    data.setdefault("devices", [])
    data.setdefault("remote_messages", [])
    return data


def _remote_save(home, data: dict) -> None:
    path = _remote_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(__import__("json").dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _code_hash(code: str) -> str:
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()


def remote(console, home, query, method, segs, body):
    action = segs[1] if len(segs) > 1 else ""
    data = _remote_load(home)
    now = time.time()
    # prune expired pending codes and old pairing failure timestamps
    data["pending"] = {k: v for k, v in data["pending"].items()
                       if float((v or {}).get("expires_at", 0)) >= now}
    failures = [float(t) for t in (data.get("pair_failures") or []) if now - float(t) < 60.0]
    data["pair_failures"] = failures
    if action == "client" and len(segs) >= 3:
        token = str(body.get("device_token") or "").strip()
        if not token:
            raw_q = query.get("_device_token") or query.get("device_token") or ""
            if isinstance(raw_q, list):
                raw_q = raw_q[0] if raw_q else ""
            token = str(raw_q or "").strip()
        if not token:
            return 401, {"error": "device token required"}
        digest = _code_hash(token)
        device = next((item for item in data["devices"] if item.get("token_sha256") == digest), None)
        if device is None:
            return 401, {"error": "invalid device token"}
        if device.get("revoked"):
            return 403, {"error": "device has been revoked"}
        device["last_seen_at"] = _now()
        if method == "GET" and segs[2] == "status" and len(segs) == 3:
            _remote_save(home, data)
            public = {k: v for k, v in device.items() if k != "token_sha256"}
            return 200, {"device": public,
                         "messages_pending": sum(1 for m in data.get("remote_messages", [])
                                                 if m.get("device_id") == device.get("id"))}
        if segs[2] == "messages" and len(segs) == 3:
            if method == "GET":
                rows = [m for m in data.get("remote_messages", [])
                        if m.get("device_id") == device.get("id")]
                return 200, {"messages": rows, "count": len(rows)}
            if method == "POST":
                text = str(body.get("text") or "").strip()
                if not text:
                    return 400, {"error": "text is required"}
                message = {"id": uuid.uuid4().hex[:12], "device_id": device.get("id"),
                           "text": text[:8000], "created_at": _now()}
                data.setdefault("remote_messages", []).append(message)
                data["remote_messages"] = data["remote_messages"][-200:]
                _remote_save(home, data)
                return 201, {"ok": True, "id": message["id"], "message": message}
        return 404, {"error": "not found"}
    if method == "POST" and action == "pair" and len(segs) == 3 and segs[2] == "start":
        code = f"{secrets.randbelow(1_000_000):06d}"
        data["pending"][_code_hash(code)] = {
            "name": str(body.get("name") or "device"),
            "created_at": _now(), "expires_at": now + 600,
        }
        _remote_save(home, data)
        return 200, {"code": code, "expires_in": 600, "name": body.get("name") or "device"}
    if method == "POST" and action == "pair" and len(segs) == 3 and segs[2] == "claim":
        if len(failures) >= 5:
            return 429, {"error": "too many pairing attempts; retry later"}
        code = str(body.get("code") or "").strip()
        if not code:
            return 400, {"error": "code is required"}
        key = _code_hash(code)
        entry = data["pending"].pop(key, None)
        if entry is None:
            failures.append(now)
            data["pair_failures"] = failures
            _remote_save(home, data)
            return 400, {"error": "invalid or expired pairing code"}
        device_id = uuid.uuid4().hex[:10]
        token = secrets.token_urlsafe(24)
        device = {"id": device_id, "name": str(body.get("name") or entry.get("name") or "device"),
                  "created_at": _now(), "last_seen_at": _now(), "revoked": False,
                  "token_sha256": _code_hash(token)}
        data["devices"].append(device)
        data["pair_failures"] = []
        _remote_save(home, data)
        public = {k: v for k, v in device.items() if k != "token_sha256"}
        return 200, {"device": public, "device_id": device_id, "token": token}
    if method == "GET" and action == "devices" and len(segs) == 2:
        devices = [{k: v for k, v in item.items() if k != "token_sha256"}
                   for item in data["devices"]]
        return 200, {"devices": devices, "count": len(devices)}
    if method == "POST" and action == "devices" and len(segs) == 4 and segs[3] == "revoke":
        device_id = segs[2]
        found = None
        for item in data["devices"]:
            if item.get("id") == device_id:
                item["revoked"] = True
                item["revoked_at"] = _now()
                found = {k: v for k, v in item.items() if k != "token_sha256"}
                break
        if found is None:
            raise KeyError(f"unknown device: {device_id}")
        _remote_save(home, data)
        return 200, {"ok": True, "device": found}
    return None
