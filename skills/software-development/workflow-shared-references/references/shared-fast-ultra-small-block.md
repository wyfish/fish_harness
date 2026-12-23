# Shared Fast Ultra-Small Completion Block

Use this reference only for fast-route work that clearly qualifies for the ultra-small shortcut.
It defines the minimum truthful completion record, not a new route or a permission to skip verification.

## When To Use

Use only when all are true:
- the active route is `fast`
- the task still satisfies the ultra-small shortcut rubric
- completion can be supported by one narrow validation or equivalent local evidence
- no missing review, skipped-check, or residual-risk fact would materially change the verdict

## Minimum Completion Block

```text
[fast-ultra-small]
route: fast
phase: execution|verification
active: ultra_small_complete
scope: local
target: <local surface>
change: <smallest truthful description>
validation: <single check | local evidence | none available>
result: pass | fail | inconclusive
skipped: none | <truthful note>
risk: none | minor:<text>
next: complete | reroute:<reason> | repair:<reason>
```

## Notes

- `phase` may stay `execution` when emitted directly from fast execution, or `verification` when used as the compact final check.
- Prefer the shortest truthful `change` and `validation` descriptions that still preserve safe resume.
- If the block would hide broader scope, uncertain acceptance, missing review truth, or materially important residual risk, do not use it.
