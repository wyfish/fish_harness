# Portable Pack Sync & Maintenance Checklist

Run after any batch of changes to the portable-dev-pack (new scripts, new adapters,
new templates, new docs, platform layer additions). Prevents the drift that
consistently appears between EN/ZH docs, HERMES ↔ Portable cross-references,
and test_suite registration.

## 1. Count Consistency (the #1 drift pattern)

After adding/removing scripts, adapters, templates, or docs, sweep ALL of these:

| File | What to Check | Pattern |
|------|--------------|---------|
| `README.md` header | Scripts, Adapters, Templates, Tests | `Version: X.X.X \| Scripts: N \| Adapters: M` |
| `README.zh-CN.md` header | Same, in Chinese | `版本: X.X.X \| 脚本: N \| 适配器: M` |
| `AGENTS.md` | "N lightweight Python scripts" | grep `lightweight` |
| `METHODOLOGY.md` | Version line + script count | Line 2-4, "N lightweight" |
| `README.md` FAQ | "includes N scripts for..." | grep `includes` |
| `README.zh-CN.md` FAQ | "包含 N 个轻量验证脚本" | grep `包含` |
| `README.md` adapter table | All adapters listed with sizes | Check `tools/` line count |
| `README.zh-CN.md` changelog | Version entries with accurate counts | grep `### v` |
| `MOBILE.md` Section 11 | "The portable pack's N scripts" | grep `portable pack` |
| `ENTERPRISE.md` | "across all N tools" | grep `across all` |

### Hermes Pack Cross-References (also stale)

| File | What to Check |
|------|--------------|
| `~/.hermes/skills/software-development/SKILL.md` | Portable Version section: script count, adapter count, version |
| `~/.hermes/skills/software-development/portable-dev-methodology/SKILL.md` | Role section: script/adapter/template counts, file architecture diagram |

## 2. Test Suite Registration

`test_suite.py` → `ALL_SCRIPTS` is a **hardcoded list** — not auto-discovered.
After creating ANY new functional script, add it there AND add its smoke test args:

```python
ALL_SCRIPTS = [
    ...
    "new-script.py",          # ← ADD HERE
]

# And in args_map (for smoke tests):
"new-script.py": ["arg1", "arg2"],   # ← ADD HERE
```

## 3. Hermes Entry SKILL.md Portable References

The `software-development/SKILL.md` has a "Portable Version" section that lists:
- Script count and names
- Tool config count and names  
- Doc list
- Template count

After adding scripts/adapters/templates to the portable pack, update these.

## 4. create-hermes-project.sh Check

This script is mostly independent but check:
- Model example in run-hermes.sh template (currently `deepseek-chat`)
- `.hermes/state/` directory structure matches current methodology

## 5. CHANGELOG Update

After every batch, add a CHANGELOG entry with:
- Script count change (X → Y)
- Adapter count change
- Template count change
- Test count change (quick + smoke + E2E)
- New platform layer additions

## 6. Scoring Reference File Consistency

The pack has multiple files that track adapter scores. They drift out of sync
when CHANGELOG gets updated optimistically ("all 9.5+") but the detailed rubric
still shows pre-enrichment scores. Check after any adapter change:

| File | What to Check |
|------|--------------|
| `references/tool-adapter-scoring.md` | Detailed 8-dimension rubric + score table |
| `references/tool-adapter-scores-*.md` | Score snapshot with trajectory table |
| `portable-dev-pack/CHANGELOG.md` | "All N adapters at X.X+ score" claims |
| `portable-dev-pack/README.zh-CN.md` | "N 个工具适配器全部 X.X+ 评分" claims |

Verification: the score table in tool-adapter-scoring.md and the Final Scores
table in tool-adapter-scores-*.md MUST agree on every adapter. If they don't,
the rubric is authoritative (per-dimension scoring with evidence) — fix the
snapshot and the CHANGELOG to match.

## 7. Platform-Layer Adapter Completeness

After adding a new platform layer (mobile, mini program, etc.) with a tool
adapter, verify all 8 adapter dimensions exist:

```bash
# Quick check: all adapters should have these sections
for adapter in tools/<platform-ide>.md; do
  echo "=== $adapter ==="
  for section in "Model Selection" "Gate.*Mapping" "Session.*Context" \
                 "Pitfalls" "Recovery" "Rules"; do
    grep -c "$section" "$adapter" | xargs -I{} echo "  $section: {}"
  done
done
```

- **Below 150 lines**: missing 3+ dimensions — enrichment needed before release
- **150-200 lines**: likely missing Session/Context or Recovery — add before next version
- **200-300 lines**: healthy — all 8 dimensions should be present
- Rule of thumb: every new adapter must have Model Selection (Lane×Model table),
  Session & Context Strategy, and Recovery BEFORE the version CHANGELOG claims
  "all adapters at 9.5+"

## 8. Final Verification

```bash
# 1. Count check
cd /Users/yuwang/ai_tools/portable-dev-pack
echo "Scripts: $(ls scripts/*.py | grep -v shared_defs | grep -v test_suite | wc -l)"
echo "Adapters: $(ls tools/ | wc -l)"
echo "Templates: $(ls templates/ | wc -l)"
echo "Docs: $(ls *.md | wc -l)"

# 2. Test suite
python3 scripts/test_suite.py --quick    # 4 × N tests must all PASS
python3 scripts/test_suite.py            # full + smoke + E2E

# 3. Cross-reference grep (check for stale counts)
grep -rn 'lightweight\|scripts.*enforce\|tool configs\|adapters' *.md | grep -v CHANGELOG
```

## Known Anti-Patterns

- **README.zh-CN stales first.** EN docs get updated during implementation; ZH file tree
  and FAQ counts are manual copies that lag behind. Always check ZH after EN.
- **METHODOLOGY.md version is a separate variable.** It's not auto-synced with
  `shared_defs.VERSION` or `test_suite.VERSION`. Update manually.
- **Adapter table in README needs manual addition.** New adapters in `tools/` are not
  auto-discovered by the README's adapter table — add the row manually.
- **Test suite reports script count in header.** If `ALL_SCRIPTS` has N entries but
  you have N+1 actual .py files, the test suite won't catch the missing entry until
  someone tries to run the smoke test on the unregistered script.
