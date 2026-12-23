---
name: github
description: "GitHub via gh CLI: PRs, issues, reviews, repos, auth."
version: 3.13.4
author: Ben Barclay (benbarclay), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [github, gh, git, pull-requests, issues, code-review, repos, auth, ci]
    category: software-development
    related_skills: [codebase-inspection, dual-review, ci-cd-integration, release-management]
---

# GitHub

## Role

GitHub workflow skill — use the `gh` CLI (REST fallback where noted) to manage
auth, issues, PR lifecycle, issue-to-PR delivery, code review, and repo
management. This skill consolidates six former skills; each workflow lives
complete in its reference file.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Any GitHub operation: auth, issues, PRs, code review, repo management
- User says "create a PR", "review this PR", "check CI status", "merge this"
- Issue-to-PR delivery workflow
- GitHub auth broken or needs setup

## Routing

| Task | Read first |
|---|---|
| Auth broken / new machine / token or SSH setup / gh login | `references/auth.md` |
| Create, triage, label, assign, close issues | `references/issues.md` |
| Branch, commit, open PR, watch CI, merge | `references/pr-workflow.md` |
| Carry an ISSUE to a verified PR (full delivery loop) | `references/issue-to-pr.md` |
| Review someone's PR: diffs, inline comments, verdict | `references/code-review.md` |
| Clone/create/fork repos, remotes, releases | `references/repo-management.md` |

Supporting assets: `scripts/gh-env.sh` + `scripts/git-credential-token.py`
(auth helpers), `templates/` (PR bodies, bug report, feature request),
`references/ci-troubleshooting.md`, `references/conventional-commits.md`,
`references/github-api-cheatsheet.md`, `references/review-output-template.md`.

## Pitfalls

1. **Not checking auth first.** `gh auth status` must succeed before any other
   command. Auth failures cascade into misleading errors downstream.
2. **Reporting CI green without checking.** Never claim CI passed without
   running `gh pr checks` yourself. CI status in the PR summary may be stale.
3. **Claiming merged without verifying.** Always check `state,mergedAt` via
   `gh pr view --json state,mergedAt` before reporting merge status.
4. **Missing thread context.** Decisions live in issue/PR comments, not
   titles. Always `gh issue view --comments` / `gh pr view --comments` before
   acting.
5. **Creating duplicates.** Sweep with `gh pr list --search` /
   `gh issue list --search` before creating anything new.

## Do Not

- Report remote state (CI, merge, release, issue state) from memory — always
  back every claim with a fresh `gh` read
- Use `gh` over raw REST when the porcelain covers the endpoint; drop to
  `gh api` only for endpoints the porcelain lacks
- Skip the reference file for a workflow — the routing table above points to
  the authoritative reference for each task type
