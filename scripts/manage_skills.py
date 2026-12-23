#!/usr/bin/env python3.11
"""Project skills directory manager (thin CLI over fish_harness.skill_manager).

Examples:
  python3.11 scripts/manage_skills.py list
  python3.11 scripts/manage_skills.py create demo --description "Demo skill" --body "..."
  python3.11 scripts/manage_skills.py install ./my-skill.zip
  python3.11 scripts/manage_skills.py install https://example.com/skill.zip --force
  python3.11 scripts/manage_skills.py sync-pack ~/some-pack software-development --force
  python3.11 scripts/manage_skills.py sync-pack ~/some-pack software-development --dry-run
  python3.11 scripts/manage_skills.py update software-development
  python3.11 scripts/manage_skills.py verify --hashes --strict
  python3.11 scripts/manage_skills.py index
  python3.11 scripts/manage_skills.py remove demo
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.skill_manager import ProjectSkillManager  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="manage <project>/skills")
    parser.add_argument("--root", default=str(ROOT), help="project root (default: this repo)")
    parser.add_argument("--home", default=None, help="home dir for caches (default ~/.fish_harness)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list discovered skills")
    create = sub.add_parser("create", help="scaffold a new skill")
    create.add_argument("name")
    create.add_argument("--description", default="")
    create.add_argument("--body", default="")
    create.add_argument("--from-file", default=None)
    install = sub.add_parser("install", help="install from local dir/zip, git URL or http(s) zip/SKILL.md")
    install.add_argument("source")
    install.add_argument("--name", default=None)
    install.add_argument("--force", action="store_true")
    remove = sub.add_parser("remove", help="delete a skill (pack roots / pack members need --force)")
    remove.add_argument("name")
    remove.add_argument("--force", action="store_true")
    sync = sub.add_parser("sync-pack", help="copy a skill pack directory into skills/<name>")
    sync.add_argument("source")
    sync.add_argument("name")
    sync.add_argument("--source-label", default="")
    sync.add_argument("--force", action="store_true")
    sync.add_argument("--dry-run", action="store_true", help="show add/remove/change diff only")
    update_p = sub.add_parser("update", help="re-sync a pack or re-install a skill from its source")
    update_p.add_argument("name")
    verify_p = sub.add_parser("verify", help="validate SKILL.md/registry/safety")
    verify_p.add_argument("--hashes", action="store_true",
                          help="also verify registry sha256 and pack tree sha256")
    verify_p.add_argument("--strict", action="store_true",
                          help="treat unregistered on-disk skills as failures")
    sub.add_parser("index", help="regenerate skills/INDEX.md")

    args = parser.parse_args()
    manager = ProjectSkillManager(args.root, home=args.home)
    as_json = False
    try:
        if args.cmd == "list":
            rows = manager.list()
            for row in rows:
                pack = f"[{row['pack']}] " if row["pack"] else ""
                print(f"{row['name']} {pack}- {row['description']} ({row['path']}/)")
            return 0
        if args.cmd == "create":
            body = args.body
            if args.from_file:
                body = pathlib.Path(args.from_file).read_text(encoding="utf-8")
            record = manager.create(args.name, args.description, body)
            manager.index()
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "install":
            record = manager.install(args.source, name=args.name, force=args.force)
            manager.index()
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "remove":
            ok = manager.remove(args.name, force=args.force)
            if ok:
                manager.index()
            print(json.dumps({"removed": ok, "name": args.name}, ensure_ascii=False))
            return 0 if ok else 1
        if args.cmd == "sync-pack":
            record = manager.sync_pack(args.source, args.name,
                                       source_label=args.source_label, force=args.force,
                                       dry_run=bool(args.dry_run))
            if not record.get("dry_run"):
                manager.index()
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "update":
            record = manager.update(args.name)
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "verify":
            report = manager.verify(hashes=bool(getattr(args, "hashes", False)),
                                    strict=bool(getattr(args, "strict", False)))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["ok"] else 1
        if args.cmd == "index":
            print(manager.index())
            return 0
    except (ValueError, FileExistsError, KeyError, OSError) as exc:
        print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
