"""Wave 4 desktop API helpers: opt-in CUA guard, voice hooks, remote pairing."""
from __future__ import annotations

import base64
import hashlib
import os
import pathlib
import secrets
import shutil
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timezone

from . import settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cua_state(home) -> dict:
    data = settings.load_home_config(home)
    raw = data.get("cua") if isinstance(data.get("cua"), dict) else {}
    prefs = raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {}
    return {
        "enabled": bool(raw.get("enabled")),
        "preferences": {
            "show_previews": bool(prefs.get("show_previews", True)),
            "show_animations": bool(prefs.get("show_animations", True)),
            "allow_system_input": bool(prefs.get("allow_system_input", False)),
        },
        "saved_apps": [item for item in (raw.get("saved_apps") or []) if isinstance(item, dict)],
        "native_helper": bool(os.environ.get("FISH_CUA_NATIVE_HELPER")),
        "note": "Opt-in only. Per-app approval is required; non-dry-run needs a configured native helper.",
    }


def _save_cua(home, state: dict) -> None:
    data = settings.load_home_config(home)
    data["cua"] = state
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
        return 200, state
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
        if not state.get("native_helper"):
            return 501, {"error": "native CUA helper is not configured; only dry-run is available"}
        return 501, {"error": "native CUA helper execution is not implemented in this build"}
    return None


def _voice_state(home) -> dict:
    data = settings.load_home_config(home)
    raw = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    return {"input_enabled": bool(raw.get("input_enabled")),
            "output_enabled": bool(raw.get("output_enabled"))}


def _save_voice(home, state: dict) -> None:
    data = settings.load_home_config(home)
    data["voice"] = state
    settings.save_home_config(home, data)


def voice(console, home, query, method, segs, body):
    state = _voice_state(home)
    action = segs[1] if len(segs) > 1 else ""
    if method == "GET" and action == "config":
        return 200, state
    if method == "POST" and action == "config":
        for key in ("input_enabled", "output_enabled"):
            if key in body:
                state[key] = bool(body.get(key))
        _save_voice(home, state)
        return 200, state
    if method == "POST" and action == "transcribe":
        if not state["input_enabled"]:
            return 403, {"error": "voice input is disabled in config"}
        encoded = body.get("audio_base64")
        if not encoded:
            return 400, {"error": "audio_base64 is required"}
        try:
            raw = base64.b64decode(str(encoded))
        except Exception as exc:
            return 400, {"error": f"invalid audio_base64: {exc}"}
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
        except Exception as exc:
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
        command = os.environ.get("FISH_VOICE_TTS_CMD", "").strip()
        if not command:
            default_say = shutil.which("say")
            if default_say:
                command = default_say
            else:
                return 400, {"error": "FISH_VOICE_TTS_CMD is not configured"}
        try:
            res = subprocess.run([command, text], capture_output=True, text=True, timeout=60)
        except Exception as exc:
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
    except Exception:
        return {"pending": {}, "devices": []}
    data.setdefault("pending", {})
    data.setdefault("devices", [])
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
