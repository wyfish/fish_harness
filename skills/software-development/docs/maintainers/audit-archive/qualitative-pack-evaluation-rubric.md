# Qualitative Pack Evaluation Rubric

Use this reference when a user asks whether a skill/workflow pack is complete, efficient, non-redundant, unambiguous, internally consistent, or commercially ready. It complements Track A/B/C: run the deterministic audit first, then use this rubric to turn evidence into an executive assessment.

## Required Evidence Before Judgement

1. Inventory: skill count, support-file count, versions, largest/smallest SKILL.md files.
2. Structural audit: frontmatter, mandatory sections, title drift, stale related_skills, missing support files, shared-reference integrity, islands/unreachable skills.
3. Trigger review: Enter When / Do Not boundaries for core controller, routers, gates, and overlapping domains.
4. Runtime-efficiency review: average/median skill size, oversized SKILL.md files, shared-reference extraction, dispatch/load policy.
5. Commercial coverage map: design/planning, implementation/debugging, testing/review/verification, CI/CD/release/rollback, security/compliance/data, observability/incident, team adoption, AI/LLM if relevant.
6. Known-results freshness: note whether Last Known Results are current snapshots or stale after structural edits.

## Scoring Dimensions

Score each 0-10 and give concrete evidence:

| Dimension | What to Check | Strong Signal |
|---|---|---|
| Completeness | lifecycle coverage and missing classes | all major delivery phases have first-class skills and clear gates |
| Efficiency | token/load cost, route split, compact outputs | next-needed-skill dispatch, fast/lean/full routing, shared references |
| Redundancy | duplicate skills/files, overlapping triggers | duplicates absent; overlaps are purposeful and have clear boundaries |
| Clarity | section consistency, Enter When/Do Not, controller authority | one controller, no competing route tables, no title drift |
| Commerciality | evidence, compliance, security, release, incident, team adoption | P0/P1 zero, evidence pack, CI audit, onboarding and rollback paths |

## Output Shape

Keep the answer direct and evidence-backed:

```text
Verdict: <production-ready / usable with P2 gaps / not ready>
Scores: completeness X/10, efficiency X/10, redundancy X/10, clarity X/10, commerciality X/10
Audit evidence: <structural/hardening results, counts, versions>
P0/P1 blockers: <none or list>
P2 optimizations: <ranked list>
Recommended roadmap: short / medium / long
```

## Common Findings to Watch For

- A shared-reference skill may intentionally omit Canon Source, but should still be judged for frontmatter consistency if the pack standard expects author/license/metadata.
- Trigger overlap is not automatically redundancy. Treat it as healthy when one skill handles route selection and another handles execution or final gates.
- Do not count historical version mentions in changelogs/release notes as stale state unless they appear in current-status sections.
- For commercial readiness, distinguish deterministic audit results from behavioral acceptance and external blind-test evidence. A simulated blind test is a P2 gap, not a blocker, if core acceptance already passes.

## Pitfalls

1. **Giving an opinion before running the pack's own audit.** Always anchor qualitative claims in inventory and audit output.
2. **Calling purposeful boundary overlap redundant.** Router/gate/executor pairs overlap by design; look for conflicting authority, not shared vocabulary.
3. **Ignoring current-user objective.** If the user asks for a scoped pack evaluation, do not drift into implementation or unrelated recommendations.
4. **Over-weighting cosmetic inconsistencies.** Section-order or metadata polish is usually P2 when structural and hardening audits pass.
