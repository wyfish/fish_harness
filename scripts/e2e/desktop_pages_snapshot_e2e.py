#!/usr/bin/env python3.11
"""r46 desktop AX + PNG snapshot regression for new capability pages.

For each page: launch dist/FishHarness.app with FISH_INITIAL_SECTION +
FISH_SNAPSHOT_PATH, verify via System Events (AX) that the Fish Harness process
and window exist, wait for exit, and validate the generated PNG size/dimensions.
"""
from __future__ import annotations

import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "dist" / "FishHarness.app" / "Contents" / "MacOS" / "FishHarness"
PAGES = ["plugins", "connections", "gateway", "reviews"]


def png_info(path: pathlib.Path) -> dict:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 24:
        raise ValueError("not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return {"bytes": len(data), "width": width, "height": height}


def ax_probe() -> dict:
    script = (
        'var se = Application("System Events");'
        'var all = se.processes(); var matches = [];'
        'for (var i = 0; i < all.length; i++) {'
        '  var n = String(all[i].name() || "");'
        '  if (n === "Fish Harness" || n === "FishHarness") matches.push(all[i]);'
        '}'
        'if (matches.length === 0) { JSON.stringify({found:false}); }'
        'else { var p = matches[0]; var ws = p.windows(); '
        'JSON.stringify({found:true, name: p.name(), windows: ws.length, title: ws.length ? ws[0].title() : "", '
        'size: ws.length ? ws[0].size() : null}); }'
    )
    result = subprocess.run(["osascript", "-l", "JavaScript", "-e", script],
                            capture_output=True, text=True, timeout=15)
    try:
        return json.loads(result.stdout.strip() or "{}")
    except ValueError:
        return {"found": False, "error": result.stderr.strip()[:200]}


def main() -> int:
    if not APP.is_file():
        print(f"APP_MISSING: {APP}")
        return 2
    report = {"ok": False, "pages": {}}
    with tempfile.TemporaryDirectory(prefix="fish-r46-pages-") as tmp:
        base = pathlib.Path(tmp)
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        for page in PAGES:
            shot = base / f"{page}.png"
            env = dict(os.environ)
            env.update({
                "FISH_HARNESS_HOME": str(home),
                "FISH_DESKTOP_CWD": str(work),
                "FISH_INITIAL_SECTION": page,
                "FISH_SNAPSHOT_PATH": str(shot),
            })
            proc = subprocess.Popen([str(APP)], env=env, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            ax = {}
            deadline = time.time() + 4.0
            while time.time() < deadline:
                ax = ax_probe()
                if ax.get("found") and int(ax.get("windows") or 0) > 0:
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.35)
            try:
                proc.wait(timeout=25)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)
            info = {}
            if shot.is_file():
                try:
                    info = png_info(shot)
                except Exception as exc:
                    info = {"error": str(exc)}
            page_ok = (ax.get("found") is True and int(ax.get("windows") or 0) > 0
                       and int(info.get("width") or 0) >= 1200
                       and int(info.get("height") or 0) >= 600
                       and int(info.get("bytes") or 0) > 10000)
            report["pages"][page] = {"ok": page_ok, "ax": ax, "png": info,
                                     "exit_code": proc.returncode}
            print(("PASS" if page_ok else "FAIL"), page,
                  json.dumps({"ax": ax, "png": info}, ensure_ascii=False))
    report["ok"] = all(item.get("ok") for item in report["pages"].values())
    print("SUMMARY", json.dumps({"ok": report["ok"],
                                  "pages": {k: v["ok"] for k, v in report["pages"].items()}},
                                 ensure_ascii=False))
    report_path = ROOT / "docs" / "E2E_R46_DESKTOP_PAGES.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
