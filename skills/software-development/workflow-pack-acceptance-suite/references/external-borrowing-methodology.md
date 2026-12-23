# External Borrowing Methodology

How to evaluate an external tool/repo and extract minimal, non-bloating
improvements into the software-development skill pack.

## The Pattern

```
ANALYZE  →  FILTER  →  IMPLEMENT  →  VERIFY
(deep)     (cost/benefit)  (minimal viable)  (checkers + sync)
```

## Step 1: Analyze (Deep Dive)

Read the external tool thoroughly:
- README, docs, concepts, architecture
- Source structure, CLI commands, workflow
- Community size, activity level, maturity

Output: structured summary covering:
- What it does (one sentence)
- Core architecture/mechanisms
- Key differentiators
- Borrowable ideas (list, not filtered)

## Step 2: Filter (Cost-Benefit per Idea)

For each borrowable idea, evaluate three axes:

| Axis | Question |
|------|----------|
| **Benefit** | Does this fill a blind spot? Reduce friction? |
| **Bloat risk** | New skills? New scripts? Architecture change? |
| **Philosophy fit** | Compatible with gate-driven lane model? |

Classification:

```
✅ Adopt     — High benefit, zero/low bloat, fits philosophy
🟡 Optional  — Medium benefit, low bloat, can defer
❌ Reject    — Low benefit OR high bloat OR philosophy conflict
```

**Rejection criteria (any one is enough):**
- Conflicts with gate-driven lane model
- Overlaps with existing mechanism (two parallel systems)
- Creates more complexity than value
- Requires architectural rewrite

**Adoption criteria:**
- Fills a proven blind spot in the pack
- Can be added as format extension (not new skill)
- ≤ 1 new script, ≤ 3 new templates
- 0 new skills (unless genuinely new domain)

## Step 3: Implement (Minimal Viable)

For each adopted idea:
1. Create the minimal file (script, template, reference)
2. Patch affected SKILL.md files (add section, not restructure)
3. Avoid backtick+colon patterns that trigger check_templates.py false positives

**Implementation checklist:**
- [ ] New files created (scripts/ references/ templates/)
- [ ] SKILL.md updated with pointers to new files
- [ ] External sync scripts checked (sync-external-docs.py)
- [ ] External tools updated if they generate project structure (create-hermes-project.sh)
- [ ] CHANGELOG updated if version bump
- [ ] README.md and README.zh-CN.md checked for version consistency

## Step 4: Verify

```bash
cd ~/.hermes/skills/software-development

# Pack-local controls (each exactly once)
./scripts/run-pack-audit.sh

# Script syntax
for f in $(find . -name "*.py" -not -path "*__pycache__*"); do
  python3 -c "import py_compile; py_compile.compile('$f', doraise=True)" || echo "FAIL: $f"
done

# External docs
python3 scripts/sync-external-docs.py --apply

# New script smoke test (if applicable)
python3 path/to/new_script.py --help 2>&1 | head -5
```

The canonical runner must pass before considering the pack-local work done. External-doc sync and the new-script smoke test remain separate because the runner does not own those surfaces.

## Anti-Patterns

❌ **Feature envy**: adopting a mechanism just because it's elegant in the source tool.
   Always ask: "would our users actually use this?"

❌ **Mirroring architecture**: copying the external tool's architecture wholesale.
   Our gate-driven lane model is the differentiator. Don't dilute it.

❌ **Premature schema-fication**: creating YAML schemas, DAG engines, or DSLs
   without proven demand. Start with prose format extensions first.

❌ **Bulk adoption**: "let's adopt 8 of their 10 features." Pick 2-4 maximum.
   Each adoption has a maintenance tax forever.

## Example: OpenSpec Borrowing (2026-06-05)

Analysis surfaced 10 borrowable ideas. Filtered to 4 adopted:

| Idea | Benefit | Bloat | Decision |
|------|---------|-------|----------|
| Archive with History | ★★★★★ fills blind spot | 1 script | ✅ Adopt |
| Delta Specs | ★★★★★ brownfield pain | 1 template | ✅ Adopt |
| Explore No-Brief | ★★★★☆ friction reduction | 0 files | ✅ Adopt |
| Project Context | ★★★★☆ friction reduction | 1 template | ✅ Adopt |
| Change Folder isolation | ★★★☆☆ | overlaps lane model | ❌ Reject |
| Artifact DAG | ★★☆☆☆ | conflicts with gates | ❌ Reject |
| Schema-driven custom | ★★★☆☆ | over-engineering | ❌ Reject |
| Bulk operations | ★★☆☆☆ | low demand | ❌ Reject |

Result: 1 new script, 3 new templates, 5 SKILL.md patches, 0 new skills.
Pack weight: 24→25 scripts, 42→43 templates. Bloat: zero.
