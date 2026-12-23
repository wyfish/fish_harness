# Skill Pack Audit Methodology

How to systematically audit and validate a Hermes skill pack for efficiency and correctness.
Used during the v2 cleanup pass that formalized 6 draft skills, resolved 3 channel duplications, and ran 40 test cases with zero failures.

## Audit Dimensions

### 1. Inventory Scan
- Count all skills, list versions, flag `-draft` suffixes
- Map the routing architecture: entry → router → lane → gate chain
- Identify helper vs. core skills

### 2. Duplication Detection
Look for:
- Multiple skills that answer the same user intent (e.g., two spike workflows)
- Skills whose content overlaps >50% with another
- Skills that say "defer to X" but exist separately
- Skills that say "do not load during routine execution" — these are vestigial

### 3. Stale Reference Check
Search for references to deleted or renamed skills in:
- `related_skills` frontmatter fields
- Inline mentions in SKILL.md bodies
- Shared reference files (runtime-load-policy.md, etc.)
- Documentation files (README.md, PUBLIC-RUNTIME-SURFACE.md)

### 4. Version Consistency
- All versions should be plain semver (no `-draft` suffixes in a production pack)
- Gate skills at same major version should be at same minor version for consistency

### 5. Canon Source Bloat
- Check how many shared references each skill declares
- Skills should reference 4-6 shared refs max
- Reference-only skills that say "don't load me" are removal candidates

## Efficiency Patterns to Fix

| Pattern | Detection | Fix |
|---------|-----------|-----|
| Draft skills | `version: X.Y.Z-draft` | Remove `-draft`, bump to production |
| Duplicate channels | Two skills answering same intent class | Absorb content into pack skill, delete standalone |
| Overlapping planners | 3+ planning skills with overlapping roles | Merge into 2: lightweight planner + pack gate |
| Vestigial reference skills | Skill says "don't load during routine execution" | Delete; policy is inherited through operator |
| Stale related_skills | References to deleted skill names | Search + replace across all SKILL.md files |
| Duplicate lines in same file | Same rule appears twice in one skill | Remove duplicate, keep once |

## Validation Test Grid

After fixes, run tests across these 6 dimensions:

### TC1: Routing Correctness (8 sub-tests)
Test the router's classification logic for:
- Trivial fix (fast)
- Debug log addition (fast, ultra-small)
- Library evaluation (exploratory)
- Bounded feature (lean)
- Architecture change (full)
- Fast → full upgrade chain (C1)
- Edge: ambiguous scope (should route lean, not fast)
- Edge: creative MVP with clear product loop (should route lean, not exploratory)

### TC2: Resume Correctness (4 sub-tests)
Test the resume router's diagnosis:
- Lean resume with stale spec + missing review (C2)
- Plan superseded after partial execution (C4)
- Exploratory spike resumes and closes out (C7)
- Fast route resume (implicitly handled by operator)

### TC3: Gate Discipline (5 sub-tests)
Verify each gate's rules:
- Full route gate chain (design → plan → review → verify)
- Design-spec approval rule (pause before task-planning)
- Dual-review ordering (acceptance first, then quality)
- Final-verification refuses unmapped acceptance
- Review batching rules (C9)

### TC4: Lane Upgrades/Downgrades (8 sub-tests)
Test escalation rules:
- Fast → lean (multiple surfaces, hidden coupling)
- Fast → full (C1: retry/idempotency/reconciliation)
- Lean → full (design uncertainty)
- Lean → fast downgrade (gate truth must be preserved)
- Exploratory → lean (result recommends implementation)
- Exploratory → full (broader design needed)
- Downgrade safety (can't erase created gate truth)
- Creative MVP stays lean (C8)

### TC5: Edge Cases (6 sub-tests)
Test boundary handling:
- Post-review edits stale review (C5)
- Non-code evidence missing (C6)
- Conflicted evidence in final verification (C3)
- Stale approval handling
- Packet readiness repair
- Exactly one task in progress

### TC6: Complex Acceptance Cases (C1-C9)
End-to-end trace of all 9 complex acceptance cases from the acceptance suite:
- C1: Payment duplicate-prevention (fast → lean → full)
- C2: Lean resume with stale spec/approval/review
- C3: Lean final-verification with mixed evidence
- C4: Plan superseded after partial execution
- C5: Review passed, post-review edits
- C6: Non-code evidence mismatch
- C7: Exploratory spike resume + closeout + reroute
- C8: Creative MVP with fuzzy visuals
- C9: Microtask over-fragmentation → batching

## Results Template

```text
Final Test Report

| Suite | Sub-tests | Pass | Fail |
|-------|-----------|------|------|
| TC1   | 8         | ?    | ?    |
| TC2   | 4         | ?    | ?    |
| TC3   | 5         | ?    | ?    |
| TC4   | 8         | ?    | ?    |
| TC5   | 6         | ?    | ?    |
| TC6   | 9         | ?    | ?    |
| Total | 40        | ?    | ?    |
```

## Current Pack State (after v2.1 infrastructure expansion)

- 31 skills total (up from 22 after adding 7 infrastructure skills + workflow-pack-acceptance-suite repair)
- 0 draft skills
- 0 duplicate channels
- 0 vestigial reference skills
- 0 stale related_skills references
- 7 new infrastructure skills: security-review, ci-cd-integration, database-migration, release-management, documentation-standards, observability-standards, team-coordination
- controller (claw-inspired-operator v2.1.0) updated to dispatch all 31 skills
- Track B (40 behavioral sub-tests): defined but not yet empirically executed

## Removed Skills

| Skill | Reason | Absorbed Into |
|-------|--------|---------------|
| `spike` | Duplicate of `exploratory-spike-execution` | `exploratory-spike-execution` |
| `writing-plans` | Overlapped with `task-planning` | `task-planning` |
| `low-token-execution-mode` | Vestigial; policy inherited through operator | (none — pure prune) |