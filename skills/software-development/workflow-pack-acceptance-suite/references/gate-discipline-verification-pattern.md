# Track C Gate Discipline Verification Pattern

When evaluating the Gate Discipline dimension for Commercial Readiness (Track C), do NOT rely on structural checks alone. Structural tools verify that files exist, versions match, and cross-references resolve — they do NOT verify that gates are actually enforced with pass/fail semantics, stale detection, or waiver paths.

Use semantic pattern checking: verify the SKILL.md content for each gate skill against the sub-dimension criteria using regex or content inspection. Here are the patterns that proved effective in the v2.7.0 audit.

## Gate Skill Verification Matrix

### design-spec (Approval Gate)

```
Check: blocks_progression
Pattern: "do not (start|begin|proceed to) implementation" OR "approval.*required" OR "must (be )?approved" OR "block.*until approved"
Expected: TRUE — gate must block progression until design is approved

Check: approval_mechanism  
Pattern: "approv(e|al)" OR "confirm(ed)?" OR "accepted"
Expected: TRUE — must have an explicit approval concept

Check: spec_shortcut
Pattern: "spec.shortcut" OR "shortcut.mode" OR "spec.lite"
Expected: TRUE — should support lightweight spec mode for lean route
```

### dual-review (Review Gate)

```
Check: acceptance_first
Pattern: "acceptance.*(first|before)" OR "acceptance.*review.*(preced|order)"
Expected: TRUE — acceptance review must precede quality review

Check: post_review_edits
Pattern: "post.review.edit" OR "after.*review.*change" OR "re-review" OR "stale.*review" OR "review.*stale"
Expected: TRUE — must detect edits after review and mark review as stale

Check: review_batch
Pattern: "batch" OR "batched" OR "multiple task"
Expected: TRUE — should support lawful review batching
```

### final-verification (Verification Gate)

```
Check: refuse_unmapped (NOTE: this is SEMANTIC, not keyword-only)
Search for: "missing" OR "unverif" OR "fail closed" OR "ambiguous" OR "insufficient"
Then verify: does the skill require blocking completion when evidence is insufficient?
Key evidence: "missing, stale, conflicted, superseded without remapping" → "keep verdict at NOT YET COMPLETE"
Expected: SEMANTIC MATCH — refusal to complete with unmapped evidence

Check: evidence_chain
Pattern: "evidence.*(chain|map|trace)" OR "acceptance.*to.*evidence"
Expected: TRUE — must map acceptance criteria to evidence

Check: l4_waiver
Pattern: "L4" OR "level.4" OR "waiver" OR "green.contract"
Expected: TRUE — must support L4 green contract with waiver path
```

### test-driven-development (TDD Enforcement)

```
Check: red_first
Pattern: "RED.*GREEN" OR "red.*before.*green" OR "write.*failing.*test.*first" OR "test.*before.*code"
Expected: TRUE — RED before GREEN is mandatory

Check: waiver
Pattern: "waiv(e|ed|er)" OR "opt.out" OR "skip"
Expected: TRUE — must have explicit waiver path for non-behavioral changes
```

## Runtime Verification Snippet

This Python snippet was used in the v2.7.0 audit. Adapt and re-run when gate skills change:

```python
import os, re

SKILL_DIR = "/Users/yuwang/.hermes/skills/software-development"

def check_skill_content(name, patterns):
    path = os.path.join(SKILL_DIR, name, "SKILL.md")
    with open(path) as f:
        content = f.read()
    results = {}
    for key, (pattern, desc) in patterns.items():
        m = re.search(pattern, content, re.IGNORECASE)
        results[key] = bool(m)
    return results

# Example usage
design_checks = check_skill_content("design-spec", {
    "blocks_progression": (r"do not (start|begin|proceed to) implementation|approval.*required", "Blocks progression"),
    "spec_shortcut": (r"spec.shortcut|shortcut.mode|spec.lite", "Shortcut mode"),
})

review_checks = check_skill_content("dual-review", {
    "acceptance_first": (r"acceptance.*(first|before)|acceptance.*review.*(preced|order)", "Acceptance first"),
    "post_review_edits": (r"post.review.edit|after.*review.*change|re-review|stale.*review", "Post-review edits"),
})

verify_checks = check_skill_content("final-verification", {
    "evidence_chain": (r"evidence.*(chain|map|trace)|acceptance.*to.*evidence", "Evidence chain"),
    "l4_waiver": (r"L4|level.4|waiver|green.contract", "L4 waiver"),
})

tdd_checks = check_skill_content("test-driven-development", {
    "red_first": (r"RED.*GREEN|red.*before.*green|write.*failing.*test.*first", "RED first"),
    "waiver": (r"waiv(e|ed|er)|opt.out|skip", "Waiver path"),
})
```

## Common False Negatives

1. **"refuse_unmapped" in final-verification**: The concept of refusing unmapped acceptance criteria may NOT use the word "refuse". Instead it uses "missing, stale, conflicted, superseded without remapping" → "keep verdict at NOT YET COMPLETE". This IS a refusal — it's just phrased as a state machine transition rather than an imperative "do not proceed." The keyword check WILL miss this if too literal. Use the SEMANTIC approach: search for the broader set of patterns, then manually verify the intent.

2. **Shared canon blocker labels**: Some gate mechanisms are defined in `workflow-shared-references/references/shared-status-templates.md` rather than in the gate skill itself. For example, `evidence_type_missing` and `non_code_evidence_missing` blocker labels live in the shared references. When a gate skill references these by name rather than redefining them, the keyword check will produce a false negative for that specific gate skill. Cross-reference the shared status templates before marking a gate as "missing" a check.

## Scoring Guideline

Apply this semantic verification to the Gate Discipline dimension:

- **95-100**: All 4 gate skills pass ALL checks (acceptance_first, post_review_edits, evidence_chain, l4_waiver, red_first, waiver, blocks_progression, spec_shortcut) with zero false negatives after semantic cross-reference
- **90-94**: All gates pass core checks but one advanced check (e.g., l4_waiver or spec_shortcut) is present only in shared references rather than the skill itself
- **85-89**: One gate skill has a genuine gap (no explicit stale detection, no waiver path)
- **<85**: Multiple gates are advisory rather than mandatory — do not ship without remediation
