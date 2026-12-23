---
name: team-coordination
description: "Coordinate dev across team: branching, review, parallel work."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [team, collaboration, branching, code-review, merge, parallel, ownership]
    related_skills: [dual-review, subagent-driven-development, task-planning, incident-response]
---

# Team Coordination

## Role

Multi-developer coordination conventions. The software-development pack is designed for single-agent execution — this skill bridges that execution model to teams. Use when work involves multiple humans or you need to integrate the pack into a team workflow.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Setting up branching conventions for a team repository
- Delegating code review to a human reviewer (not the pack's dual-review)
- Assigning tasks from a plan to specific developers
- Resolving merge conflicts that span multiple developers' work
- Coordinating parallel task execution across team members
- Onboarding a new developer to the team's workflow

## Quick Reference

For detailed conventions, see the following reference files:

| Topic | Reference |
|-------|-----------|
| Branching strategy (trunk-based + Git Flow) | `references/branching-strategy.md` |
| Task ownership and assignment conventions | `references/task-ownership-guide.md` |
| Human code review process + checklist | `references/human-code-review-guide.md` |
| Merge conflict resolution | `references/merge-conflict-resolution.md` |
| Parallel workstream coordination | `references/parallel-workstreams.md` |
| Human + Agent dual-review integration | `references/human-agent-review-integration.md` |
| Multi-agent coordination protocol | `references/multi-agent-coordination.md` |
| **Coordinator handoff & recovery protocol** | `references/coordinator-handoff-protocol.md` |
| **Subagent partial progress specification** | `references/subagent-progress-spec.md` |
| **Cross-session async task pattern** | `references/async-task-pattern.md` |
| Branch conventions + CI compliance | `templates/branch-strategy-reference.md` |
| Sensitive task escalation | `templates/human-oversight-checklist.md` |
| Team visibility dashboard | `templates/team-dashboard-template.md` |
| **GitHub PR automation guide** | `references/github-pr-automation-guide.md` |
| **PR checklist template** | `templates/github-pr-template.md` |

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/distributed_lock.py` | TTL-based advisory file lock for multi-developer coordination. acquire/release/status/list/cleanup. Prevents silent file conflicts during parallel work. |
| `scripts/team_dashboard.py` | Real-time dashboard generator. Reads .hermes/state/ artifacts and displays task status, review queue, active locks. Supports --json, --markdown, --watch. |
| `scripts/review_notifier.py` | Pending human review checker. Scans .hermes/state/ for DONE tasks awaiting human sign-off. Alerts on reviews waiting >4h. Supports --slack, --json, --since. |
| `scripts/sla_tracker.py` | SLA/SLO compliance tracker. Tracks review latency, merge latency, task velocity, blocker resolution. Configurable thresholds with breach detection. Supports --json, init, log. |
| `scripts/pr_auto_label.py` | PR auto-labeler based on changed files, diff size, and PR body content. Supports --json output for CI integration. |

## Core Coordination Rules

### Branching
- Trunk-based is recommended. Start there, graduate to Git Flow only if you have a release manager + formal QA.
- Branch naming: `feature/<slug>`, `fix/<slug>`, `chore/<slug>`, `docs/<slug>`, `release/v<semver>`, `hotfix/<slug>`.
- Branches live <24 hours. Use feature flags for >1-day work.

### Task Ownership
- Exactly one owner per task. Shared ownership = nobody owns it.
- Owner is responsible for implementation AND for getting review.
- Independent tasks CAN run in parallel if file surfaces are disjoint. Declare dependency chains explicitly.

### Review
- Agent dual-review runs FIRST. Human review only after agent review passes.
- Human review required for: merges to main, auth/payment/data-mutating paths, new contributors, >200 line changes.
- Never skip agent dual-review because "a human already reviewed it" — they catch different things.

### Merge Conflicts
- Second merger resolves. After resolving, re-run tests. Never force-push to main.

### Parallel Work
- Before touching any file, check: `git log --since="1 day ago" --oneline -- path/to/file.py`.
- Communicate blockers immediately with expected resolution time.

## Team Workflow Integration with the Pack

The pack runs per-session. In a team context:

| Pack Component | Team Adaptation |
|----------------|-----------------|
| `engineering-workflow-router` | One developer routes, shares route decision in task thread |
| `design-spec` | Written collaboratively, approved by tech lead |
| `task-planning` | Produced by lead, assigned to developers |
| `dual-review` | Agent runs it; human reviewer also checks |
| `final-verification` | Tech lead or designated verifier runs before merge |
| `fast-path-execution` | Any developer can execute independently |

**Multi-session protocol:**
When a task spans multiple developer sessions, use `references/multi-session-state-protocol.md`.
Minimum rules:
1. Save pack state artifacts (spec, plan, review outcomes) in `.hermes/state/` with an explicit persistence policy.
2. Create a short-lived lock before editing shared state artifacts or high-conflict code surfaces.
3. Developer pulling the task reads state artifacts, active locks, git status, and open PR/task-board conflicts before starting.
4. Developer completing or pausing the task writes a handoff record and releases locks.
5. If artifact basis, lock status, or review freshness is unknown, route to `engineering-workflow-router` before continuing implementation.
6. Never treat transcript memory as authoritative state when `.hermes/state/` exists.

### GitHub PR Review Integration

When the team uses GitHub pull requests for code review, the pack integrates as follows. The human reviewer is the final gate; the pack's agent review is a pre-flight quality gate that catches issues before human time is spent.

**PR workflow state machine:**

```
Agent dual-review → PR opened → Human review requested → Human approves → Merge
                         ↓ (if agent review fails)
                    Fix issues → Re-run agent review → Re-request human review
```

**Step-by-step integration:**

1. **After agent dual-review passes:**
   - Create the PR via `gh pr create --base main --head feature/<slug> --title "<title>" --body "<description>"`
   - Include the agent review summary in the PR body as a collapsible section
   - Request human reviewers: `gh pr edit <pr-number> --add-reviewer <github-handle>`

2. **Human review protocol:**
   - Human reviewer checks: architecture fit, naming, boundary decisions, product behavior
   - Human does NOT re-check: syntax, linting, type errors (agent review covers these)
   - Human can request changes via GitHub review comments; agent addresses them per the pack's dual-review re-review protocol

3. **After human approval:**
   - Merge via `gh pr merge <pr-number> --squash --delete-branch`
   - If CI checks were added/changed by this PR, verify they pass after merge
   - Run `final-verification` against the merged state on main

4. **Review delegation rules:**
   - For auth/payment/data-mutating paths: minimum 2 human reviewers
   - For >200 line PRs: split into smaller PRs or require 2 reviewers
   - For new contributors: senior reviewer required
   - Agent review MUST pass before requesting human review — never skip this

5. **Re-review triggers (stale review detection):**
   - Any new commit after human approval → review is stale → re-request human review
   - Any new commit after agent review passes → re-run agent review before re-requesting human
   - Force-pushes invalidate all prior review state — re-run both agent and human review from scratch

**PR checklist template (include in PR body):** See `templates/github-pr-template.md` for the full template. Use this as the PR body when opening via `gh pr create --body-file .github/PULL_REQUEST_TEMPLATE.md`.

### PR Automation

The pack includes automated PR tooling (`scripts/pr_auto_label.py`) for labeling,
reviewer assignment, and CI integration. Full code examples and GitHub Actions
workflow: `references/github-pr-automation-guide.md`.

Quick reference:
- `pr_auto_label.py` classifies PRs by changed files, diff size, and PR body
- Auto-assigns reviewers by role (security-lead, backend-lead, tech-lead, etc.)
- Supports `--format json` for CI pipeline integration
- PR checklist template: `templates/github-pr-template.md`

### PR Template Installation

```bash
mkdir -p .github
cp ~/.hermes/skills/software-development/team-coordination/templates/github-pr-template.md \
   .github/PULL_REQUEST_TEMPLATE.md
```

## Reference

- `references/multi-agent-validation-trace.md` — Validated coordination scenarios: Lean (32 steps, 5 agents), Full (39 steps + 8 stress tests, 6 agents). State directory convention and artifact schema included.
- `references/multi-agent-coordination.md` — Agent role assignment, parallel lane coordination protocol, state sharing artifact schema, conflict resolution matrix, and anti-parallelization rules.
- `references/async-task-pattern.md` — Cross-session async task execution via cron jobs. Pattern for running multi-agent pipelines that outlive a single session. Includes watchdog cron for review notifications.
- `references/coordinator-handoff-protocol.md` — Coordinator SPOF recovery: backup design, artifact-based handoff, session ID tracking.
- Scripts: `distributed_lock.py` (TTL locks), `team_dashboard.py` (live dashboard), `review_notifier.py` (pending review alerts), `sla_tracker.py` (SLO compliance), `pr_auto_label.py` (PR classification).

## Pitfalls

1. **"It's just a small change" bypassing review.** Small changes cause big outages. Every merge to `main` goes through review.

2. **Reviewing without pulling the branch.** Reading a diff in the browser catches ~60% of issues. Pulling and running locally catches the other 40%.

3. **Long-lived feature branches.** Branches that live >3 days accumulate merge conflicts, miss CI changes, and create integration hell. Use feature flags to merge early.

4. **Two developers silently working on the same file.** `git log --since="1 day ago"` before starting is free. Merge conflicts are expensive.

5. **Skipping the pack's dual-review because "a human already reviewed it."** Human review and agent review catch different things. Both are required.

6. **Coordinator SPOF in multi-agent mode.** When one agent acts as Coordinator (owning the plan and dispatching tasks), the entire parallel pipeline blocks if the Coordinator session is interrupted. Mitigate by: (a) persisting plan state to `.hermes/state/plan.json` with `backup_coordinator` and `coordinator_session_id` fields, (b) designating a backup Coordinator agent in the plan metadata, (c) having implementers write partial progress artifacts so a replacement Coordinator can resume without losing work. Full recovery procedure: `references/coordinator-handoff-protocol.md`. Never dispatch without handoff preparation — if the Coordinator goes down without `coordinator_session_id` in the plan, the backup cannot distinguish a handoff from a fresh start.

## Do Not

- Merge to `main` without review, even for "trivial" fixes
- Force-push to shared branches
- Push without re-running tests
- Let a branch live more than 48 hours without merging or flagging
- Skip communicating a blocker because "it'll be resolved soon"
