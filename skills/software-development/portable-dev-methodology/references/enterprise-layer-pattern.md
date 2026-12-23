# Enterprise Layer Pattern

Session: 2026-06-12
From: User request to "补充企业级部署的多代理和协作层"

## What ENTERPRISE.md Covers

10 sections bridging the single-dev portable pack to team/organization scale:

1. Team Coordination — file-lock.py, team-status.py, review-alert.py, sla-check.py, preflight.py
2. Branching Strategy — trunk-based, naming conventions, PR size limits (XS-XL)
3. Multi-Agent Orchestration — 3 patterns: sequential, parallel, Hermes-only autonomous
4. Human + Agent Review — 3-phase review, GitHub PR integration, re-review trigger matrix
5. CI/CD Integration — GitHub Actions workflow, pre-commit hooks, SLA cron
6. Incident Response — hotfix lane 9-step flow + 24h regression obligation
7. Onboarding — Day 1 → Week 2 plan for new team members
8. Scaling Patterns — 3-5, 10-20, 50+ developer tier strategies
9. Compliance & Audit — .state/ as SOC2/GDPR audit trail, SLA reports
10. Limitations — when to use full Hermes pack instead

## PR Template

`templates/pr-template.md` — GitHub PULL_REQUEST_TEMPLATE.md with:
- Methodology status table (spec/plan/review freshness)
- Risk assessment matrix
- Human review checklist (6 items)
- Post-merge verification

## Cross-Tool Task Handoff

The `.state/` directory is the universal bridge between tools:
Alice (Claude) → .state/spec.md → Bob (Codex) → .state/plan.md → Carol (Cursor) → ...
This works because all 7 adapters read/write the same artifact format.

## When to Add Enterprise Layer

Trigger when the portable pack has:
- 5+ team coordination scripts ported
- All tool adapters at 8.0+ score
- CI/CD pipeline configured
- User asks about team/multi-agent/compliance deployment
