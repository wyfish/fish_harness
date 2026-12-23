# Portable Pack Testing Protocol

Run these checks after ANY change to the portable pack (scripts, templates, install.sh, AGENTS.md, METHODOLOGY.md).

## Quick Check (30 seconds)

```bash
cd portable-dev-pack

# 1. All scripts compile
for f in scripts/*.py; do
  python3 -c "import py_compile; py_compile.compile('$f', doraise=True)" || echo "FAIL: $f"
done

# 2. Self-test suite
python3 scripts/test_suite.py --quick
```

## Full Check (2 minutes)

```bash
# 3. --version on every script
for f in scripts/*.py; do
  out=$(python3 "$f" --version 2>&1) || true
  echo "$out" | grep -q "1.2" || echo "MISSING version: $f"
done

# 4. Install dry-run
bash scripts/install.sh /tmp/test-portable --dry-run 2>&1 | grep -c 'Would'

# 5. Fresh install
rm -rf /tmp/test-portable && mkdir /tmp/test-portable
bash scripts/install.sh /tmp/test-portable 2>&1 | grep -c '✅'

# 6. Update mode
bash scripts/install.sh /tmp/test-portable --update 2>&1 | grep -c 'updated'

# 7. Verify key files created
ls /tmp/test-portable/AGENTS.md /tmp/test-portable/QUICKSTART.md \
   /tmp/test-portable/.state/.gitignore /tmp/test-portable/.state/test_suite.py

# 8. Smoke: run lane-contract in installed project
cd /tmp/test-portable
git init 2>/dev/null; git add . 2>/dev/null
python3 .state/lane-contract.py --lane fast --git-diff
```

## Stale Count Sweep

```bash
# After adding/removing scripts, run this to find stale counts:
grep -rn '14 scripts\|13 scripts\|6 scripts\|7 scripts\|7 templates\|8 templates' \
  --include='*.md' . | grep -v CHANGELOG
```

## Common Bugs Caught

1. **Bare `return` at module level.** The `--version` injection can put `return`
   outside a function. Fix with `sys.exit(0)` or by wrapping in `if __name__`.

2. **Subcommand scripts need pre-parse `--version` check.** Scripts with
   `add_subparsers(dest="cmd", required=True)` must check `sys.argv` for
   `--version` before `parse_args()`.

3. **Variable name mismatch after injection.** If the injection changes
   `args` to `a` or vice versa, the version handler uses the wrong variable.

4. **install.sh counts drift.** The script list in install.sh must match
   `ls scripts/*.py | wc -l`. templates/ count must match `ls templates/ | wc -l`.
