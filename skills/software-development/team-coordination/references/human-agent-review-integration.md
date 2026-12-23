# Human + Agent Dual-Review Integration

The pack's `dual-review` is an agent-level gate. Human review is a complementary, non-optional layer for team contexts. This document defines their interaction.

## Combined Review Pipeline

```text
Task complete → dual-review (agent: acceptance + quality)
              → human review (correctness, design, security)
              → both pass → mergeable
```

**Ordering rule:** Agent dual-review runs FIRST. If it fails, return to implementation. Human review runs only after agent review passes — don't waste human attention on problems automation could catch.

## Human Review Handoff Packet

When a task is ready for human review, produce this packet alongside the dual-review artifact:

```text
Human Review: T3 (Column selection UI)
=======================================
Author: @carol
Agent dual-review: PASS (acceptance ✓, quality ✓)
Coverage: acceptance mapped to criteria, tests pass, lint clean
Changed surface: 3 files, +120/-30 lines
Key decisions reviewer should check:
  1. Column picker uses virtual scroll — verify at 100+ columns
  2. Default selection logic is in selector.ts:42-68
  3. Keyboard navigation edge cases (shift+click range)
Automated evidence: test output attached, lint report clean
```

## Escalation: When Human Review Overrides Agent Review

Agent review PASS + human review REJECT → defend the rejection with specific evidence:
```text
REJECT reason: <concrete failure, not restated opinion>
Affected: <file:line or behavior>
Expected vs actual: <gap>
Fix scope: <narrow rework or redesign>
```

Agent review FAIL + human review OVERRIDE → rare; requires documented waiver:
```text
OVERRIDE: <waiver reason, linked issue or decision record>
Accepted risk: <explicit>
Review by: <tech lead sign-off>
```
