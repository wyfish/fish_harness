#!/usr/bin/env python3
"""In-process desktop PNG snapshot E2E (no screen-recording permission needed).

Launches dist/FishHarness.app with FISH_SNAPSHOT_PATH, checks PNG header/dimensions,
optionally compares against a baseline via scripts/e2e/png_diff.swift.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import struct
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "dist" / "FishHarness.app" / "Contents" / "MacOS" / "FishHarness"
BASELINE = ROOT / "docs" / "e2e_baseline" / "desktop_chat.png"


def png_size(path: pathlib.Path) -> tuple[int, int]:
    raw = path.read_bytes()[:24]
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    w, h = struct.unpack(">II", raw[16:24])
    return w, h


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--max-ratio", default="0.055")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="fish_snapshot_") as tmp:
        base = pathlib.Path(tmp)
        work = base / "work"
        work.mkdir()
        home = base / "home"
        snap = base / "snapshot.png"
        env = dict(os.environ)
        env.update({"FISH_HARNESS_HOME": str(home), "FISH_DESKTOP_CWD": str(work),
                    "FISH_SNAPSHOT_PATH": str(snap)})
        proc = subprocess.Popen([str(APP)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.time() + 20
            while time.time() < deadline and not snap.exists():
                time.sleep(0.25)
            proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.terminate()
        if not snap.exists():
            print("FAIL snapshot: no PNG produced")
            return 1
        w, h = png_size(snap)
        size = snap.stat().st_size
        if w < 1000 or h < 600 or size < 20_000:
            print("FAIL snapshot: suspicious", w, h, size)
            return 1
        baseline = pathlib.Path(args.baseline)
        result = {"width": w, "height": h, "bytes": size}
        if args.update_baseline:
            baseline.parent.mkdir(parents=True, exist_ok=True)
            baseline.write_bytes(snap.read_bytes())
            print("PASS snapshot baseline_updated", json.dumps(result))
            return 0
        if baseline.exists():
            diff = subprocess.run(["swift", str(ROOT / "scripts/e2e/png_diff.swift"),
                                   str(baseline), str(snap), args.max_ratio],
                                  capture_output=True, text=True, timeout=60)
            try:
                d = json.loads(diff.stdout.strip().splitlines()[-1])
            except Exception:
                d = {"ok": False, "stdout": diff.stdout[-300:], "stderr": diff.stderr[-300:]}
            result["diff"] = d
            if not d.get("ok"):
                print("FAIL snapshot_diff", json.dumps(result))
                return 1
            print("PASS snapshot_diff", json.dumps(result))
            return 0
        print("PASS snapshot", json.dumps(result))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
