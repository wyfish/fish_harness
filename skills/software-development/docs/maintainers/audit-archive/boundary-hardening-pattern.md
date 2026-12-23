# Boundary Hardening Pattern

Use this reference when an audit finds a skill boundary that is ambiguous because its criteria rely on abstract concepts that models must interpret semantically rather than check mechanically.

## Pattern

When a skill boundary (route classification, shortcut eligibility, gate entry) depends on abstract criteria like "single-surface", "one behavior unit", or "cheap correction", models will misclassify at the edges. The fix is NOT to write more explanation of the abstract concept — it's to add a concrete negative blocking checklist that converts every known edge case into a mechanical yes/no check.

## Steps

1. **Identify the abstract criterion.** Which phrase requires semantic judgment? (e.g. "single-surface means one local behavior unit")

2. **Collect edge cases from the corpus.** Look at the existing edge-case reference file (e.g. `ultra-small-boundary-misclassification-cases.md`) or generate cases from past misclassifications.

3. **Extract concrete triggers from each edge case.** For each case, ask: "what specific property makes this NOT qualify?" Convert that property into a checklist item. Examples:
   - "change touches permissions, auth, or access control" ← from the permission-gate edge case
   - "change adds retry, idempotency, fallback, or reconciliation logic" ← from the retry edge case
   - "change alters a default value or feature flag" ← from the config-default edge case

4. **Structure as "Do NOT … when ANY are true."** Place the block list immediately after the positive criteria, so the model reads: "enter when ALL positive criteria are true AND NONE of these negative triggers are true."

5. **Add a fallback pointer.** If unsure after the checklist, point to the full edge-case corpus. Treat the task as blocked unless it clearly passes both passes.

6. **Run the audit.** Confirm no structural regression. Re-run behavioral tests that exercise the boundary. Verify the block list catches every edge case from the corpus.

## Canonical Example: Ultra-Small Shortcut (2026-05-15)

**Before (ambiguous):**
```
Use the shortcut only when all are true:
- single-surface means one local behavior unit, not merely one file
- failure impact is local and correction is cheap
- broader framing would add no meaningful truth
```

Problem: "is this one behavior unit?" requires semantic interpretation. "Fix typo" is clearly one unit. "Change notification defaults for system vs marketing vs error" touches one file but three behavior branches — the model must judge. Models sometimes get this wrong.

**After (hardened):**
```
Use the shortcut only when all are true:
[5 positive criteria unchanged]

Do NOT use the shortcut when ANY are true:
- change touches permissions, auth, or access control
- change adds or modifies retry, idempotency, fallback, or reconciliation logic
- change alters a default value, feature flag, or config that affects runtime behavior
- change modifies logging level, alert threshold, or any ops-visible signal
- change involves more than one behavior goal
- change alters test assertions in a way that redefines expected behavior
- change touches pricing, billing, or business-policy computation
- change modifies error handling that chooses a fallback value or default
- change touches rollout, migration, or upgrade-path logic
- local evidence is inconclusive after narrow validation
- acceptance is interpretive rather than directly verifiable
- hidden coupling to another surface appears during implementation

If unsure, scan the edge-case corpus.
```

Result: the model no longer needs to judge "is this one behavior unit?" — it checks 12 concrete properties, all mechanically answerable. Every known edge case from the corpus maps to at least one block-list item.

## When to Apply

- After a behavioral audit finds boundary misclassification patterns
- When a skill's Enter When criteria use abstract nouns ("surface", "behavior unit", "meaningful truth")
- When an existing edge-case corpus exists but isn't wired into the skill's decision path
- When a user reports that a skill "sometimes gets routing wrong" on tasks that seem similar

## When NOT to Apply

- When criteria are already mechanical (file count, test pass/fail, explicit labels)
- When the boundary only has 2-3 rare edge cases — a checklist may add more noise than signal
- When the abstract concept genuinely can't be reduced to property checks (e.g. "is this design contested?")

## Audit Integration

After applying this pattern:
1. Re-run structural audit to confirm no regression
2. Re-run behavioral tests that exercise the boundary (TC1.2, TC1.6, TC4.1-4.2, TC5.6 for ultra-small)
3. Check that every edge case from the corpus maps to at least one block-list item
4. Check that no block-list item is redundant with another or with a positive criterion
5. Update CHANGELOG and last-known-acceptance-status