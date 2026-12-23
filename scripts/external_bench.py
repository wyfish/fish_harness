#!/usr/bin/env python3.11
"""External-style agent benchmark harness (file-editing / tool-use tasks).

Tasks live in a JSONL dataset (default ``scripts/bench_tasks/external_smoke.jsonl``)
where each line is::

    {"id": "...", "prompt": "...", "setup": {"relpath": "content"},
     "verify": [{"kind": "file_contains", "path": "x.py", "text": "..."},
                {"kind": "python", "code": "import ...; assert ..."},
                {"kind": "file_absent", "path": "y"}]}

The harness runs the real agent loop against a throwaway workspace per task,
scores pass/fail deterministically, and compares pass@1 with a recorded
baseline (``scripts/external_baseline.json``). Without an API key it skips
honestly (exit 2) instead of fabricating numbers.

Modes:
  --record              run the dataset and write the baseline JSON
  (default)             run the dataset and compare against the baseline
  --gate                offline check: baseline exists, dataset hash matches,
                        baseline pass rate meets the configured threshold
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DEFAULT_DATASET = ROOT / "scripts" / "bench_tasks" / "external_smoke.jsonl"
DEFAULT_BASELINE = ROOT / "scripts" / "external_baseline.json"
MODEL = os.environ.get("FISH_DEEPSEEK_MODEL", "deepseek-flash")
BASE_URL = os.environ.get("FISH_DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")


def load_tasks(path: pathlib.Path) -> list[dict]:
    tasks: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        row = json.loads(line)
        if not isinstance(row, dict) or not row.get("id") or not row.get("prompt"):
            raise ValueError(f"invalid task row: {line[:80]}")
        tasks.append(row)
    return tasks


def dataset_sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _safe_rel(work: pathlib.Path, rel: str) -> pathlib.Path:
    target = (work / rel).resolve()
    root = work.resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"task path escapes workspace: {rel}")
    return target


def verify_task(work: pathlib.Path, task: dict) -> dict:
    """Deterministically verify one task's workspace against its checks."""
    checks: list[dict] = []
    for check in task.get("verify") or []:
        kind = str(check.get("kind") or "")
        ok = False
        detail = ""
        try:
            if kind == "file_contains":
                target = _safe_rel(work, str(check["path"]))
                text = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
                ok = str(check.get("text") or "") in text
                detail = f"exists={target.is_file()} len={len(text)}"
            elif kind == "file_absent":
                ok = not _safe_rel(work, str(check["path"])).exists()
            elif kind == "python":
                proc = subprocess.run([sys.executable, "-c", str(check["code"])],
                                      cwd=str(work), capture_output=True, text=True, timeout=60)
                ok = proc.returncode == 0
                detail = (proc.stderr or proc.stdout or "")[-300:]
            else:
                detail = f"unknown verify kind: {kind}"
        except Exception as exc:  # noqa: BLE001 - verification failures are data
            ok = False
            detail = f"{type(exc).__name__}: {exc}"
        checks.append({"kind": kind, "ok": bool(ok), "detail": detail})
    return {"passed": bool(checks) and all(item["ok"] for item in checks), "checks": checks}


def score_results(results: list[dict]) -> dict:
    total = len(results)
    passed = sum(1 for item in results if item.get("passed"))
    return {"tasks": total, "passed": passed,
            "pass_rate": round(passed / total, 4) if total else 0.0}


def run_tasks(tasks: list[dict], runner, timeout: float = 120.0) -> list[dict]:
    """Run ``runner(prompt, work_dir, timeout)`` per task in a clean workspace."""
    results: list[dict] = []
    for task in tasks:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work = pathlib.Path(tmp) / "work"
            work.mkdir()
            for rel, content in (task.get("setup") or {}).items():
                target = _safe_rel(work, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, str):
                    target.write_text(content, encoding="utf-8")
                else:
                    target.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
            error = ""
            try:
                runner(str(task["prompt"]), str(work), timeout)
            except Exception as exc:  # noqa: BLE001 - a crash is a failed task
                error = f"{type(exc).__name__}: {exc}"
            verdict = verify_task(work, task)
            results.append({"id": task["id"], "passed": bool(verdict["passed"] and not error),
                            "error": error, "checks": verdict["checks"]})
    return results


def _load_api_key() -> str:
    if os.environ.get("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"]
    for candidate in (pathlib.Path.home() / ".fish_harness" / ".env",
                      pathlib.Path.home() / ".hermes" / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("DEEPSEEK_API_KEY="):
                value = stripped.split("=", 1)[1].strip().strip("'\"")
                if value:
                    os.environ["DEEPSEEK_API_KEY"] = value
                    return value
    return ""


def _agent_runner(model: str, home: pathlib.Path):
    from fish_harness.agent import FishAgent

    def run(prompt: str, work: str, timeout: float) -> None:
        config = {
            "provider": "deepseek",
            "model": model,
            "permission_mode": "workspace-write",
            "approval_policy": "auto",
            "max_steps": 12,
            "providers": {"deepseek": {
                "name": "DeepSeek", "base_url": BASE_URL, "key_env": "DEEPSEEK_API_KEY",
                "default_model": model, "models": [model],
                "api_mode": "chat_completions", "timeout": 180}},
        }
        agent = FishAgent.create(cwd=work, config=config, home=str(home))
        try:
            agent.run(prompt + "\n\nWork in the current directory using tools. "
                               "Create/modify the files directly; do not ask questions.",
                      timeout=timeout)
        finally:
            agent.close()

    return run


def gate_check(dataset: pathlib.Path, baseline_path: pathlib.Path,
               min_pass_rate: float | None = None) -> dict:
    """Offline gate: baseline exists, bound to this dataset, meets threshold."""
    checks: list[dict] = []
    if not baseline_path.is_file():
        return {"passed": False, "checks": [
            {"name": "external_baseline.exists", "ok": False, "detail": str(baseline_path)}]}
    try:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return {"passed": False, "checks": [
            {"name": "external_baseline.valid_json", "ok": False, "detail": str(exc)}]}
    actual_hash = dataset_sha256(dataset) if dataset.is_file() else ""
    checks.append({"name": "external_baseline.dataset_exists", "ok": dataset.is_file(),
                   "detail": str(dataset)})
    checks.append({"name": "external_baseline.dataset_hash",
                   "ok": bool(actual_hash) and actual_hash == baseline.get("dataset_sha256"),
                   "detail": f"expected={baseline.get('dataset_sha256')} actual={actual_hash}"})
    threshold = float(min_pass_rate if min_pass_rate is not None
                      else baseline.get("min_pass_rate", baseline.get("pass_rate", 0.0)) or 0.0)
    rate = float(baseline.get("pass_rate", 0.0) or 0.0)
    checks.append({"name": "external_baseline.pass_rate", "ok": rate >= threshold,
                   "detail": f"pass_rate={rate} threshold={threshold} tasks={baseline.get('tasks')}"})
    return {"passed": all(item["ok"] for item in checks), "checks": checks,
            "baseline": {"pass_rate": rate, "tasks": baseline.get("tasks"),
                         "model": baseline.get("model"), "dataset_sha256": baseline.get("dataset_sha256")}}


def main() -> int:
    parser = argparse.ArgumentParser(description="external-style agent benchmark")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--timeout", type=float, default=150.0)
    args = parser.parse_args()
    dataset = pathlib.Path(args.dataset)
    baseline_path = pathlib.Path(args.baseline)
    if args.gate:
        result = gate_check(dataset, baseline_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1
    if not _load_api_key():
        print("SKIP external benchmark: DEEPSEEK_API_KEY is not set (env or ~/.fish_harness/.env)")
        return 2
    tasks = load_tasks(dataset)
    if args.limit > 0:
        tasks = tasks[:args.limit]
    with tempfile.TemporaryDirectory(prefix="fish-external-bench-home-") as home:
        results = run_tasks(tasks, _agent_runner(args.model, pathlib.Path(home)),
                            timeout=args.timeout)
    summary = score_results(results)
    payload = {"dataset": str(dataset), "dataset_sha256": dataset_sha256(dataset),
               "model": args.model, **summary, "results": results}
    passed = True
    if args.record:
        baseline_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    else:
        if not baseline_path.is_file():
            print("FAIL: baseline missing; run with --record first")
            return 1
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        threshold = float(baseline.get("pass_rate", 0.0) or 0.0)
        payload["baseline_pass_rate"] = threshold
        passed = summary["pass_rate"] >= threshold and \
            baseline.get("dataset_sha256") == payload["dataset_sha256"]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
