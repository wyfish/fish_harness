# External Documentation Consistency Audit Checklist

Full 6-dimension audit for the explicitly declared maintained external documents after any pack structural change.
Run this after `sync-external-docs.py --apply` and `sync-counts.py --fix` — those tools
handle structured metric lines and prose counts but cannot detect structural section gaps,
evidence-scope omissions, or inline version tag drift.

## Files Under Audit

| # | Path |
|---|------|
| 1 | `~/ai_tools/software-development-quickstart.md` |
| 2 | `~/ai_tools/software-development-quickstart.zh-CN.md` |
| 3 | `~/ai_tools/software-development-training-manual.md` |
| 4 | `~/ai_tools/software-development-training-manual.zh-CN.md` |
| 5 | `~/ai_tools/portable-dev-pack/AGENTS.md` |
| 6 | `~/ai_tools/portable-dev-pack/README.md` |
| 7 | `~/ai_tools/portable-dev-pack/README.zh-CN.md` |
| 8 | `~/ai_tools/portable-dev-pack/METHODOLOGY.md` |
| 9 | `~/ai_tools/portable-dev-pack/METHODOLOGY.zh-CN.md` |
| 10 | `~/ai_tools/portable-dev-pack/QUICKSTART.md` |
| 11 | `~/ai_tools/portable-dev-pack/QUICKSTART.zh-CN.md` |
| 12 | `~/ai_tools/portable-dev-pack/CHANGELOG.md` |

## Dimension 1: Version Number — All docs at current version

```bash
# Check version declarations in first 10 lines
for f in README.md README.zh-CN.md METHODOLOGY.md METHODOLOGY.zh-CN.md; do
  echo "=== $f ==="
  head -5 ~/ai_tools/portable-dev-pack/$f | grep -i version
done
head -5 ~/ai_tools/software-development-quickstart.md | grep v
head -5 ~/ai_tools/software-development-quickstart.zh-CN.md | grep v
head -5 ~/ai_tools/software-development-training-manual.md | grep v
head -5 ~/ai_tools/software-development-training-manual.zh-CN.md | grep v
```

**Known gaps:** AGENTS.md has no version tag (by design — acceptance-suite pitfall 19).
QUICKSTART.md / QUICKSTART.zh-CN.md also lack version lines.

**Watch for:** inline version tags within a file that contradict the header version.
Example: METHODOLOGY.md L4 says `v3.2.0` but L5 says `Version 3.0.1`.

## Dimension 2: 5 Gates — Gate lists consistent across all docs

```bash
# Count gate entries in each doc's gate listing section
grep -n '^###\|^[0-9]\. \*\*' ~/ai_tools/portable-dev-pack/AGENTS.md | grep -i 'spec\|plan\|review\|verif'
grep -n '^###' ~/ai_tools/portable-dev-pack/METHODOLOGY.md | grep -A2 'Gate Reference'
grep -n '^###' ~/ai_tools/portable-dev-pack/METHODOLOGY.zh-CN.md | grep -A2 '门禁'
```

**Normative reference:** AGENTS.md L35-39 defines the 5 gates: Spec → Plan → Independent Review → Dual Review → Final Verification.

**Common blind spot:** METHODOLOGY.md/METHODOLOGY.zh-CN.md Gate Reference section (~L92-113/~L91-112)
may list only 4 gates (missing Independent Review) even though lane chain descriptions above
correctly include it. This is a structural section gap — the lane descriptions are updated
but the standalone Gate Reference subsections are NOT.

## Dimension 3: Independent Review (a)(b)(c)(d) Evidence Scope

```bash
# Verify (d) runtime behavioral verification appears in all docs that describe the gate
grep -c 'runtime\|behavioral\|运行时' ~/ai_tools/portable-dev-pack/AGENTS.md
grep -c 'runtime\|behavioral\|运行时' ~/ai_tools/portable-dev-pack/README.md
grep -c 'runtime\|behavioral\|运行时' ~/ai_tools/portable-dev-pack/CHANGELOG.md
grep -c '运行时行为验证' ~/ai_tools/software-development-quickstart.md
grep -c '运行时行为验证' ~/ai_tools/software-development-quickstart.zh-CN.md
grep -c '运行时行为验证' ~/ai_tools/software-development-training-manual.md
grep -c '运行时行为验证' ~/ai_tools/software-development-training-manual.zh-CN.md
```

**Normative reference:** AGENTS.md L37 defines ALL FOUR: (a) grep, (b) compile, (c) logic, (d) runtime behavioral verification.

**Common blind spot:** CHANGELOG.md lists the new gate feature but may only document (a)(b)(c),
omitting (d) runtime verification. v3.2.0 CHANGELOG L9-10 has this gap.

## Dimension 4: 4-Layer Enforcement Chain (L0→L1→L2→L3)

```bash
# Check for stale "3-layer" or "3L" references
grep -rn '3-layer\|3L\|3 层\|三层' ~/ai_tools/*.md ~/ai_tools/portable-dev-pack/*.md | grep -v CHANGELOG
# Should return 0 matches (except historical context like "3L→4L" upgrade notes)
```

**Normative reference:** workflow doc L465: `4 层（L0 AGENTS.md → L1 Memory → L2 gate-enforce → L3 watchdog）`

**Note:** L1 (Memory Mandate) is Hermes-specific and not expected in portable-pack docs.
The portable AGENTS.md has L0 (L11), L2 (L203), and L3 (L257-260) but no explicit 4-layer table — this is by design.

## Dimension 5: create-hermes-project.sh Typical Flow

```bash
grep -n 'Independent Reviewer\|独立审查' ~/ai_tools/create-hermes-project/create-hermes-project.sh
# Expect match around L843 — step 4 in the Typical flow
```

**Verify the flow has 7 steps:** Operator → Coordinator → Implementers → **Independent Reviewer** → Reviewer → Verifier → Archive. If Independent Reviewer is missing, the script's README template won't tell users about the new gate.

## Dimension 6: sync-counts 0 Drift

```bash
cd ~/ai_tools/portable-dev-pack && python3 scripts/sync-counts.py
# Expected: "All prose counts match filesystem. No drift."
```

## v3.2.0 Subagent-B Audit Results (2026-07-10)

| Dimension | Result | Key Finding |
|-----------|--------|-------------|
| 1. Version 3.2.0 | PARTIAL PASS | METHODOLOGY.md L5: `Version 3.0.1` (L4 says `v3.2.0` — self-contradictory) |
| 2. 5 Gates | FAIL | METHODOLOGY.md L92-113: Gate Reference lists only 4 gates (missing Independent Review) |
| 3. (a)(b)(c)(d) | FAIL | CHANGELOG.md L9-10: only (a)(b)(c), missing (d) runtime behavioral verification |
| 4. L0-L3 Chain | PASS | No stale "3-layer" references found |
| 5. create-hermes-project.sh | PASS | L843: Independent Reviewer at step 4 |
| 6. sync-counts | PASS | 0 drift, manifest OK |

Total: 3 FAILs, 3 PASSes, 1 PARTIAL PASS.
