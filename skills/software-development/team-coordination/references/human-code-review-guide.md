# Human Code Review Guide

The pack's `dual-review` is an agent-level gate. Human review is complementary.

## When Human Review is Required

- All merges to `main` (trunk-based) or `develop` (Git Flow)
- Changes to auth, payment, or data-mutating paths
- First contribution from a new team member
- Changes >200 lines (higher risk of missed issues)

## Review Delegation

```text
PR #142: Add CSV export endpoint
Author: @alice
Reviewers: @bob (required), @carol (optional)
Pack review: dual-review (acceptance + quality with automated checks)
```

**Reviewer responsibilities:**
- Within 4 business hours: acknowledge the review request
- Within 24 hours: complete review or explicitly reassign
- Review the diff, not just the description
- Pull the branch and test locally for non-trivial changes
- Use the review template:

```markdown
## Review: PR #142

### Correctness
- [ ] Logic handles edge cases (empty input, max size, error states)
- [ ] No race conditions or ordering assumptions

### Quality
- [ ] Tests cover the changed behavior
- [ ] Code is simpler than the problem
- [ ] No dead code or commented-out blocks

### Security
- [ ] Input validation exists server-side
- [ ] No secrets in the diff
- [ ] Auth/permission checks are server-side, not client-only

### Verdict
- [ ] APPROVE — merge when ready
- [ ] REQUEST CHANGES — see inline comments
- [ ] COMMENT — non-blocking observations
```

## Templates

- `templates/human-oversight-checklist.md`: Escalation checklist for sensitive tasks (auth, payment, PII). Agent runs dual-review first, then escalates to human.
- `templates/branch-strategy-reference.md`: Trunk-based development conventions with naming rules and CI compliance check script.
