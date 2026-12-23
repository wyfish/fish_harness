# Workflow Feedback Log

Append-only log of usage feedback signals for the engineering workflow pack.
Referenced by `workflow-pack-acceptance-suite/references/usage-feedback-telemetry-model.md`.

Each entry: date, source (session / pilot / issue), skill or gate touched,
signal type (friction, bypass attempt, false positive, missing coverage),
and the follow-up action taken.

| Date | Source | Skill / Gate | Signal | Action |
|------|--------|--------------|--------|--------|
| 2026-07-28 | pack review | inventory / audits | Ungoverned skill (`dogfood`) inside pack dir broke structural+hardening+pytest+sync | Moved to standalone skill; added pack-repo pre-commit hook |
