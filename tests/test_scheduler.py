"""T12: cron scheduler (schedule parsing, jobs store, tick, executions, CLI) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import scheduler  # type: ignore
except Exception:  # pragma: no cover - RED phase
    scheduler = None

T0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


def _at(minutes: int, base: datetime = T0) -> datetime:
    return base + timedelta(minutes=minutes)


class ScheduleTests(unittest.TestCase):
    def test_parse_schedule_kinds(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        self.assertEqual(scheduler.parse_schedule("every 30m")["minutes"], 30)
        self.assertEqual(scheduler.parse_schedule("15m")["kind"], "interval")
        self.assertEqual(scheduler.parse_schedule("every 2 hours")["minutes"], 120)
        once = scheduler.parse_schedule("in 10m", now=T0)
        self.assertEqual(once["kind"], "once")
        self.assertEqual(scheduler._parse_dt(once["run_at"]), _at(10))
        iso = scheduler.parse_schedule("2030-01-01T00:00:00+00:00")
        self.assertEqual(iso["kind"], "once")
        cron = scheduler.parse_schedule("*/5 * * * *")
        self.assertEqual((cron["kind"], cron["expr"]), ("cron", "*/5 * * * *"))
        with self.assertRaises(ValueError):
            scheduler.parse_schedule("banana")
        with self.assertRaises(ValueError):
            scheduler.parse_schedule("99 * * * *")

    def test_compute_next_run(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        cron = scheduler.parse_schedule("*/15 * * * *")
        self.assertEqual(scheduler.compute_next_run(cron, T0), _at(15))
        weekly = scheduler.parse_schedule("0 9 * * 1")
        nxt = scheduler.compute_next_run(weekly, T0)  # T0 is a Thursday
        self.assertEqual(nxt, datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc))
        interval = scheduler.parse_schedule("30m")
        self.assertEqual(scheduler.compute_next_run(interval, _at(7)), _at(37))
        once = scheduler.parse_schedule("in 10m", now=T0)
        self.assertEqual(scheduler.compute_next_run(once, T0), _at(10))
        self.assertIsNone(scheduler.compute_next_run(once, _at(20)))


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_store_create_list_update_delete(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        store = scheduler.CronStore(self.home)
        job = store.create(name="job1", prompt="say hi", schedule="every 10m", now=T0)
        self.assertEqual(len(job["id"]), 8)
        self.assertTrue(job["enabled"])
        self.assertEqual(job["state"], "scheduled")
        self.assertEqual(scheduler._parse_dt(job["next_run_at"]), _at(10))
        self.assertEqual(job["repeat"], {"times": None, "completed": 0})
        self.assertEqual([j["id"] for j in store.jobs()], [job["id"]])
        store.update_job(job["id"], description="x")
        self.assertEqual(store.get(job["id"])["description"], "x")
        self.assertTrue(store.delete(job["id"]))
        self.assertIsNone(store.get(job["id"]))

    def test_tick_runs_due_script_once(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        store = scheduler.CronStore(self.home)
        job = store.create(name="script job", schedule="every 1m",
                           script="echo hello-script", now=T0)
        sched = scheduler.Scheduler(self.home, config={"provider": "echo", "model": "echo"})
        self.assertEqual(sched.tick(now=T0), [])
        results = sched.tick(now=_at(2))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "ok")
        self.assertIn("hello-script", results[0]["output"])
        refreshed = store.get(job["id"])
        self.assertEqual(refreshed["last_status"], "ok")
        self.assertEqual(scheduler._parse_dt(refreshed["next_run_at"]), _at(3))
        self.assertEqual(sched.tick(now=_at(2)), [])  # at-most-once
        logs = sched.logs(job["id"])
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["status"], "ok")

    def test_tick_agent_prompt_mode_and_output_file(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        store = scheduler.CronStore(self.home)
        job = store.create(name="agent job", prompt="ping", schedule="every 1m",
                           workdir=str(self.project), now=T0)
        sched = scheduler.Scheduler(self.home, config={"provider": "echo", "model": "echo"})
        results = sched.tick(now=_at(1))
        self.assertEqual(results[0]["status"], "ok")
        self.assertEqual(results[0]["output"], "echo: ping")
        out_dir = self.home / "cron" / "output" / job["id"]
        self.assertTrue(any(out_dir.glob("*.txt")))

    def test_repeat_completion_and_failure_streak(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        store = scheduler.CronStore(self.home)
        job = store.create(name="twice", schedule="every 1m", script="echo x",
                           repeat_times=2, now=T0)
        sched = scheduler.Scheduler(self.home, config={"provider": "echo", "model": "echo"})
        sched.tick(now=_at(1))
        self.assertEqual(store.get(job["id"])["repeat"]["completed"], 1)
        sched.tick(now=_at(2))
        final = store.get(job["id"])
        self.assertEqual(final["repeat"]["completed"], 2)
        self.assertFalse(final["enabled"])
        self.assertEqual(final["state"], "completed")
        self.assertIsNone(final["next_run_at"])
        self.assertEqual(sched.tick(now=_at(10)), [])
        bad = store.create(name="bad", schedule="every 1m", script="exit 3", now=T0)
        res = sched.tick(now=_at(1))
        self.assertEqual(res[0]["status"], "error")
        self.assertEqual(res[0]["exit_code"], 3)
        self.assertEqual(store.get(bad["id"])["failure_streak"], 1)

    def test_run_now_pause_resume_remove(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        store = scheduler.CronStore(self.home)
        job = store.create(name="manual", schedule="every 60m", script="echo manual-run", now=T0)
        sched = scheduler.Scheduler(self.home, config={"provider": "echo", "model": "echo"})
        res = sched.run_now(job["id"])
        self.assertEqual(res["status"], "ok")
        self.assertIn("manual-run", res["output"])
        sched.pause(job["id"])
        self.assertEqual(store.get(job["id"])["state"], "paused")
        self.assertEqual(sched.tick(now=_at(120)), [])
        sched.resume(job["id"], now=_at(120))
        resumed = store.get(job["id"])
        self.assertTrue(resumed["enabled"])
        self.assertEqual(scheduler._parse_dt(resumed["next_run_at"]), _at(180))
        self.assertTrue(sched.remove(job["id"]))

    def test_cli_cron_commands(self):
        self.assertIsNotNone(scheduler, "scheduler module missing")
        from fish_harness import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["cron", "add", "--name", "j1", "--prompt", "hello",
                                       "--every", "10m", "--home", str(self.home),
                                       "--cwd", str(self.project)]), 0)
        job_id = out.getvalue().strip().splitlines()[-1]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["cron", "list", "--json", "--home", str(self.home)]), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["id"], job_id)
        self.assertEqual(cli.main(["cron", "pause", job_id, "--home", str(self.home)]), 0)
        self.assertEqual(cli.main(["cron", "resume", job_id, "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["cron", "run", job_id, "--provider", "echo",
                                       "--home", str(self.home), "--cwd", str(self.project)]), 0)
        self.assertEqual(json.loads(out.getvalue())["output"], "echo: hello")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["cron", "logs", job_id, "--json",
                                       "--home", str(self.home)]), 0)
        self.assertEqual(len(json.loads(out.getvalue())), 1)
        self.assertEqual(cli.main(["cron", "rm", job_id, "--home", str(self.home)]), 0)


if __name__ == "__main__":
    unittest.main()
