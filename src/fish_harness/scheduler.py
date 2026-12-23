"""Cron/scheduled jobs: schedule parsing, JSON store, at-most-once tick and execution log.

Mirrors Hermes' cron subsystem in miniature: jobs.json (definitions) + executions
(storage) + a tick that advances ``next_run_at`` *before* executing so a crash
never double-fires a job.
"""
from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import secrets
import sqlite3
import subprocess
import threading
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone

from .platform_utils import file_lock, run_shell


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


_DUR = re.compile(
    r"^(?:(every|in)\s+)?(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|"
    r"h|hr|hrs|hour|hours|d|day|days)$", re.IGNORECASE)
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def _duration_seconds(amount: str, unit: str) -> int:
    key = unit.lower()
    if key.startswith("sec") or key == "s":
        factor = 1
    elif key.startswith("min") or key == "m":
        factor = 60
    elif key.startswith("h"):
        factor = 3600
    else:
        factor = 86400
    return int(amount) * factor


def validate_cron(expr: str) -> str:
    parts = str(expr).split()
    if len(parts) != 5:
        raise ValueError(f"cron expression must have 5 fields: {expr!r}")
    bounds = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
    for field, (lo, hi) in zip(parts, bounds):
        for token in field.split(","):
            token = token.strip()
            if not token:
                raise ValueError(f"invalid cron field: {expr!r}")
            base, _, step_text = token.partition("/")
            if step_text:
                if not step_text.isdigit() or int(step_text) <= 0:
                    raise ValueError(f"invalid cron step: {token!r}")
            if base == "*":
                continue
            if "-" in base:
                a, _, b = base.partition("-")
                if not (a.isdigit() and b.isdigit()):
                    raise ValueError(f"invalid cron range: {token!r}")
                start, end = int(a), int(b)
                if start > end or start < lo or end > hi:
                    raise ValueError(f"cron range out of bounds: {token!r}")
            else:
                if not base.isdigit():
                    raise ValueError(f"invalid cron value: {token!r}")
                value = int(base)
                if value < lo or value > hi:
                    raise ValueError(f"cron value out of bounds: {token!r}")
    return " ".join(parts)


def parse_schedule(spec, now=None) -> dict:
    """Parse cron / interval / once specs into a normalized schedule dict."""
    reference = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
    if isinstance(spec, dict):
        kind = spec.get("kind")
        if kind == "cron":
            expr = validate_cron(spec.get("expr", ""))
            return {"kind": "cron", "expr": expr, "display": spec.get("display") or expr}
        if kind == "interval":
            minutes = float(spec.get("minutes", 0))
            if minutes <= 0:
                raise ValueError("interval requires positive minutes")
            return {"kind": "interval", "minutes": minutes,
                    "display": spec.get("display") or f"every {minutes:g}m"}
        if kind == "once":
            run_at = _iso(_parse_dt(spec.get("run_at")))
            return {"kind": "once", "run_at": run_at, "display": spec.get("display") or run_at}
        raise ValueError(f"unknown schedule kind: {kind!r}")
    text = str(spec or "").strip()
    if not text:
        raise ValueError("empty schedule")
    match = _DUR.match(text)
    if match:
        prefix, amount, unit = match.group(1) or "", match.group(2), match.group(3)
        seconds = _duration_seconds(amount, unit)
        if seconds <= 0:
            raise ValueError(f"invalid duration: {spec!r}")
        if prefix.lower() == "in":
            run_at = reference + timedelta(seconds=seconds)
            return {"kind": "once", "run_at": _iso(run_at), "display": f"in {amount}{unit}"}
        minutes = seconds / 60 if seconds % 60 else seconds // 60
        display = text if prefix.lower() == "every" else f"every {minutes:g}m"
        return {"kind": "interval", "minutes": minutes, "display": display}
    try:
        run_at = _parse_dt(text)
        return {"kind": "once", "run_at": _iso(run_at), "display": _iso(run_at)}
    except ValueError:
        pass
    expr = validate_cron(text)
    return {"kind": "cron", "expr": expr, "display": expr}


def _field_match(field: str, value: int, lo: int, hi: int) -> bool:
    if value < lo or value > hi:
        return False
    for token in field.split(","):
        token = token.strip()
        base, _, step_text = token.partition("/")
        step = int(step_text) if step_text else 1
        if base == "*":
            if (value - lo) % step == 0:
                return True
            continue
        if "-" in base:
            a, _, b = base.partition("-")
            start, end = int(a), int(b)
        else:
            start = end = int(base)
        if start <= value <= end and (value - start) % step == 0:
            return True
    return False


def compute_next_run(schedule: dict, after: datetime) -> datetime | None:
    after = _parse_dt(after)
    kind = schedule.get("kind")
    if kind == "interval":
        return after + timedelta(minutes=float(schedule["minutes"]))
    if kind == "once":
        run_at = _parse_dt(schedule["run_at"])
        return run_at if run_at > after else None
    if kind != "cron":
        raise ValueError(f"unknown schedule kind: {kind!r}")
    fields = schedule["expr"].split()
    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = start.date()
    end_day = day + timedelta(days=366 * 5)
    while day <= end_day:
        month_ok = _field_match(fields[3], day.month, 1, 12)
        dow_value = (day.weekday() + 1) % 7  # cron: 0=Sunday
        dow_ok = _field_match(fields[4], dow_value, 0, 7) or (
            dow_value == 0 and _field_match(fields[4], 7, 0, 7))
        dom_ok = _field_match(fields[2], day.day, 1, 31)
        if fields[2] != "*" and fields[4] != "*":
            day_ok = dom_ok or dow_ok
        else:
            day_ok = dom_ok and dow_ok
        if month_ok and day_ok:
            for hour in range(24):
                if not _field_match(fields[1], hour, 0, 23):
                    continue
                for minute in range(60):
                    candidate = datetime.combine(day, time(hour, minute), tzinfo=timezone.utc)
                    if candidate < start:
                        continue
                    if _field_match(fields[0], minute, 0, 59):
                        return candidate
        day += timedelta(days=1)
    return None


class CronStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.dir = self.home / "cron"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "jobs.json"
        self.lock_path = self.dir / ".jobs.lock"
        self._lock = threading.RLock()

    @contextmanager
    def _locked(self):
        with self._lock:
            with file_lock(self.lock_path, blocking=True):
                yield

    def load(self) -> dict:
        if not self.path.is_file():
            return {"jobs": {}, "updated_at": None}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"jobs": {}, "updated_at": None}
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), dict):
            return {"jobs": {}, "updated_at": None}
        return data

    def save(self, data: dict) -> None:
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def jobs(self) -> list[dict]:
        data = self.load()
        return sorted(data["jobs"].values(), key=lambda j: (j.get("created_at") or "", j.get("id") or ""))

    def get(self, job_id: str):
        return (self.load().get("jobs") or {}).get(job_id)

    def create(self, *, name: str = "", prompt: str = "", schedule=None, script: str | None = None,
               workdir: str | None = None, agent: str | None = None, model: str | None = None,
               provider: str | None = None, deliver: str = "local", repeat_times: int | None = None,
               now=None, no_agent: bool | None = None, max_retries: int = 0,
               retry_backoff_seconds: float = 30.0, notify_url: str = "") -> dict:
        if schedule is None:
            raise ValueError("schedule required")
        reference = _parse_dt(now) if now is not None else datetime.now(timezone.utc)
        parsed = parse_schedule(schedule, now=reference)
        next_run = compute_next_run(parsed, reference)
        job = {
            "id": secrets.token_hex(4),
            "name": name or (prompt[:24] if prompt else "job"),
            "prompt": prompt or "",
            "script": script,
            "no_agent": bool(script) if no_agent is None else bool(no_agent),
            "schedule": parsed,
            "schedule_display": parsed.get("display", ""),
            "repeat": {"times": repeat_times, "completed": 0},
            "enabled": True,
            "state": "scheduled",
            "created_at": _iso(reference),
            "next_run_at": _iso(next_run) if next_run else None,
            "last_run_at": None,
            "last_status": None,
            "last_error": None,
            "failure_streak": 0,
            "deliver": deliver,
            "workdir": workdir,
            "agent": agent,
            "model": model,
            "provider": provider,
            "max_retries": max(0, int(max_retries or 0)),
            "retry_backoff_seconds": max(0.0, float(retry_backoff_seconds or 0.0)),
            "retry_attempt": 0,
            "notify_url": str(notify_url or "").strip(),
            "next_retry_at": None,
            "dead_at": None,
        }
        with self._locked():
            data = self.load()
            data["jobs"][job["id"]] = job
            self.save(data)
        return job

    def update_job(self, job_id: str, **fields) -> dict | None:
        with self._locked():
            data = self.load()
            job = (data.get("jobs") or {}).get(job_id)
            if job is None:
                return None
            job.update(fields)
            self.save(data)
            return job

    def delete(self, job_id: str) -> bool:
        with self._locked():
            data = self.load()
            removed = (data.get("jobs") or {}).pop(job_id, None)
            if removed is not None:
                self.save(data)
            return removed is not None


def _post_dead_letter_alert(url: str, payload: dict) -> dict:
    """Best-effort POST of a dead-letter alert; never raises into the scheduler."""
    import json
    import urllib.error
    import urllib.request
    from .permissions import validate_outbound_url
    try:
        url = validate_outbound_url(url, allow_loopback_http=True)
    except ValueError as exc:
        return {"ok": False, "error": f"invalid notify_url: {exc}"[:300]}

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return {"ok": 200 <= int(getattr(response, "status", 200)) < 300, "error": ""}
    except (OSError, ValueError, TypeError, RuntimeError, TimeoutError, AttributeError) as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


class Scheduler:
    def __init__(self, home, config: dict | None = None, runner=None, now_fn=None):
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.config = config or {}
        self.store = CronStore(self.home)
        self.runner = runner
        self.now_fn = now_fn
        self.lock_path = self.home / "cron" / ".tick.lock"
        self.db_path = self.home / "cron" / "executions.db"
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        from .platform_utils import configure_sqlite
        configure_sqlite(self._conn)
        self._lock = threading.RLock()
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS executions (
                    id TEXT PRIMARY KEY, job_id TEXT, started_at TEXT, finished_at TEXT,
                    status TEXT, exit_code INTEGER, output TEXT, error TEXT)""")
            self._conn.commit()

    def _now(self) -> datetime:
        return _parse_dt(self.now_fn()) if self.now_fn else datetime.now(timezone.utc)

    @contextmanager
    def _tick_lock(self):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(self.lock_path, blocking=False) as locked:
            yield locked

    def _record(self, job_id: str, started_at: str, status: str, exit_code: int,
                output: str, error: str | None) -> str:
        execution_id = secrets.token_hex(5)
        finished_at = _iso(datetime.now(timezone.utc))
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO executions (id, job_id, started_at, finished_at, status,"
                " exit_code, output, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (execution_id, job_id, started_at, finished_at, status, int(exit_code or 0),
                 str(output or ""), error))
            self._conn.commit()
        out_dir = self.home / "cron" / "output" / job_id
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{execution_id}.txt").write_text(str(output or ""), encoding="utf-8")
        return execution_id

    def _default_agent_run(self, job: dict) -> tuple[str, str, int, str | None]:
        from .agent import FishRuntime
        from .types import UserInput

        config = copy.deepcopy(self.config or {})
        if job.get("model"):
            config["model"] = job["model"]
        if job.get("provider"):
            config["provider"] = job["provider"]
        cwd = str(job.get("workdir") or ".")
        runtime = FishRuntime(cwd, config=config, home=self.home, provider=None,
                              agent=job.get("agent"))
        try:
            session = runtime.sessions.create(cwd=cwd, model=str(config.get("model", "mock-model")),
                                              extra={"source": f"cron:{job['id']}",
                                                     "agent": job.get("agent")})
            thread = runtime.create_thread(session=session)
            thread.start()
            try:
                thread.submit(UserInput(text=str(job.get("prompt") or "")))
                try:
                    timeout = float((self.config or {}).get("cron_agent_timeout", 60) or 60)
                except (TypeError, ValueError):
                    timeout = 60.0
                timeout = max(5.0, min(3600.0, timeout))
                idle = thread.wait_idle(timeout=timeout)
                reply = thread.log.last_assistant_text()
                abort_reason = ""
                if not idle:
                    abort_reason = f"agent turn timed out after {int(timeout)}s"
                else:
                    events = list(getattr(thread.log, "events", []) or [])
                    for item in reversed(events):
                        etype = getattr(item, "type", "")
                        if etype == "turn_started":
                            break
                        if etype == "turn_aborted":
                            data = getattr(item, "data", {}) or {}
                            abort_reason = str(data.get("reason") or "aborted")
                            break
                if abort_reason:
                    return "error", reply, 1, f"agent turn failed: {abort_reason}"
            finally:
                thread.stop(timeout=3)
            return "ok", reply, 0, None
        finally:
            try:
                runtime.mcp.close_all()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass

    def _execute(self, job: dict, when: datetime) -> dict:
        started_at = _iso(when)
        status = "ok"
        output = ""
        error = None
        exit_code = 0
        if job.get("script"):
            cwd = str(job.get("workdir") or self.home)
            try:
                proc = run_shell(str(job["script"]), cwd=cwd,
                                 capture_output=True, text=True, timeout=60)
                output = (proc.stdout or "") + (proc.stderr or "")
                exit_code = proc.returncode
                if proc.returncode != 0:
                    status, error = "error", f"script exited with code {proc.returncode}"
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                status, error, exit_code = "error", f"{type(exc).__name__}: {exc}", 1
        elif self.runner is not None:
            try:
                status, output, exit_code, error = self.runner(job)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                status, error, exit_code = "error", f"{type(exc).__name__}: {exc}", 1
        elif str(job.get("prompt") or "").strip():
            try:
                status, output, exit_code, error = self._default_agent_run(job)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                status, error, exit_code = "error", f"{type(exc).__name__}: {exc}", 1
        else:
            status, error = "error", "job has neither prompt nor script"
        execution_id = self._record(job["id"], started_at, status, exit_code, output, error)
        fresh = self.store.get(job["id"]) or job
        completed = int((fresh.get("repeat") or {}).get("completed", 0)) + 1
        times = (fresh.get("repeat") or {}).get("times")
        attempt = int(fresh.get("retry_attempt", 0) or 0)
        max_retries = max(0, int(fresh.get("max_retries", 0) or 0))
        retry_attempt = 0
        dead_letter = False
        updates = {
            "last_run_at": started_at, "last_status": status, "last_error": error,
            "repeat": {"times": times, "completed": completed},
            "failure_streak": 0 if status == "ok" else int(fresh.get("failure_streak", 0)) + 1,
        }
        if status != "ok" and max_retries > 0:
            if attempt < max_retries:
                backoff = max(0.0, float(fresh.get("retry_backoff_seconds", 30.0) or 0.0))
                delay = backoff * (2 ** attempt)
                retry_at = when + __import__("datetime").timedelta(seconds=delay)
                retry_attempt = attempt + 1
                upcoming_raw = fresh.get("next_run_at")
                upcoming = _parse_dt(upcoming_raw) if upcoming_raw else None
                chosen = retry_at
                if upcoming is not None and upcoming < chosen:
                    chosen = upcoming
                updates.update({
                    "enabled": True, "state": "scheduled",
                    "next_run_at": _iso(chosen),
                    "next_retry_at": _iso(retry_at),
                    "retry_attempt": retry_attempt,
                })
            else:
                dead_letter = True
                updates.update({
                    "enabled": False, "state": "dead", "next_run_at": None,
                    "dead_at": _iso(when), "retry_attempt": attempt,
                })
        elif status == "ok":
            updates.update({"retry_attempt": 0, "next_retry_at": None})
            if times is not None and completed >= times:
                updates.update({"enabled": False, "state": "completed", "next_run_at": None})
        elif times is not None and completed >= times:
            updates.update({"enabled": False, "state": "completed", "next_run_at": None})
        if dead_letter:
            notify = str(fresh.get("notify_url") or "").strip()
            if notify:
                notify_row = _post_dead_letter_alert(notify, {
                    "job_id": job["id"], "name": fresh.get("name") or job.get("name") or "",
                    "status": status, "error": error, "attempts": attempt + 1,
                    "when": started_at,
                })
                updates.update({"last_notify_ok": bool(notify_row.get("ok")),
                                "last_notify_error": notify_row.get("error") or ""})
        self.store.update_job(job["id"], **updates)
        return {"execution_id": execution_id, "job_id": job["id"], "status": status,
                "exit_code": exit_code, "output": output, "error": error}

    def tick(self, now=None) -> list[dict]:
        now_dt = _parse_dt(now) if now is not None else self._now()
        results: list[dict] = []
        with self._tick_lock() as locked:
            if not locked:
                return []
            data = self.store.load()
            jobs = sorted((data.get("jobs") or {}).values(),
                          key=lambda j: (j.get("next_run_at") or "", j.get("id") or ""))
            for job in jobs:
                if not job.get("enabled") or job.get("state") != "scheduled":
                    continue
                if not job.get("next_run_at"):
                    continue
                if _parse_dt(job["next_run_at"]) > now_dt:
                    continue
                # Advance next_run_at BEFORE executing: at-most-once semantics.
                upcoming = compute_next_run(job["schedule"], now_dt)
                advanced = {"next_run_at": _iso(upcoming) if upcoming else None}
                if upcoming is None:
                    advanced.update({"enabled": False, "state": "completed"})
                self.store.update_job(job["id"], **advanced)
                results.append(self._execute(job, now_dt))
        return results

    def run_now(self, job_id: str, now=None) -> dict:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(f"unknown job: {job_id}")
        return self._execute(job, _parse_dt(now) if now is not None else self._now())

    def pause(self, job_id: str) -> dict | None:
        return self.store.update_job(job_id, enabled=False, state="paused")

    def resume(self, job_id: str, now=None) -> dict | None:
        job = self.store.get(job_id)
        if job is None:
            return None
        reference = _parse_dt(now) if now is not None else self._now()
        next_run = compute_next_run(job["schedule"], reference)
        return self.store.update_job(job_id, enabled=True, state="scheduled",
                                     next_run_at=_iso(next_run) if next_run else None)

    def remove(self, job_id: str) -> bool:
        return self.store.delete(job_id)

    @staticmethod
    def _execution_dict(row) -> dict:
        item = dict(row)
        try:
            start = _parse_dt(item.get("started_at"))
            finish = _parse_dt(item.get("finished_at"))
            item["duration_ms"] = max(0, int((finish - start).total_seconds() * 1000))
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            item["duration_ms"] = None
        return item

    def logs(self, job_id: str, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM executions WHERE job_id=? ORDER BY started_at DESC, id DESC LIMIT ?",
                (job_id, int(limit))).fetchall()
        return [self._execution_dict(row) for row in rows]

    def log(self, job_id: str, execution_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM executions WHERE job_id=? AND id=?",
                (job_id, str(execution_id))).fetchone()
        return self._execution_dict(row) if row is not None else None


def start_tick_thread(scheduler, interval: float = 15.0):
    """Run ``scheduler.tick()`` periodically on a daemon thread.

    The desktop backend has no external cron driver; without this, scheduled
    jobs would never fire. Returns ``(stop_event, thread)``.
    """
    import threading

    stop = threading.Event()
    try:
        period = max(1.0, float(interval or 15.0))
    except (TypeError, ValueError):
        period = 15.0

    def _loop():
        while not stop.is_set():
            try:
                scheduler.tick()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass
            stop.wait(period)

    thread = threading.Thread(target=_loop, name="fish-cron-tick", daemon=True)
    thread.start()
    return stop, thread
