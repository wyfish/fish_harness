# GitHub PR Automation Guide

Complete code examples for PR auto-labeling, reviewer assignment, and CI integration using the pack's team-coordination scripts.

## PR Auto-Label

Automatically classifies PRs based on changed files, diff size, and PR body content.

```bash
# Label a PR based on changed files and diff size
python3 team-coordination/scripts/pr_auto_label.py \
    --changed-files "src/auth/login.py,src/api/users.py" \
    --diff-stats "+120,-45" \
    --pr-body "Add OAuth2 support for enterprise SSO" \
    --format text

# JSON output for programmatic use
python3 team-coordination/scripts/pr_auto_label.py \
    --changed-files "$(git diff --name-only main...HEAD | tr '\n' ',')" \
    --diff-stats "$(git diff --shortstat main...HEAD | awk '{print $4","$6}')" \
    --pr-body-file .github/PULL_REQUEST_TEMPLATE.md \
    --format json
```

**Output includes:**
- File-based labels: `area:frontend`, `area:backend`, `area:security`, `area:database`, etc.
- Size labels: `size:xs` through `size:xl`
- Content labels: `breaking`, `hotfix`, `wip`, `ai-generated`
- Suggested reviewers by role (security-lead, backend-lead, tech-lead, etc.)
- Suggested CI checks to run

## Auto-Assign Reviewers from Labels

```bash
# Get suggested reviewers as JSON
REVIEWERS=$(python3 team-coordination/scripts/pr_auto_label.py \
    --changed-files "$FILES" --format json | jq -r '.suggested_reviewers[].role')

# Auto-assign via gh CLI (requires team mapping in CODEOWNERS or config)
for role in $REVIEWERS; do
    case $role in
        security-lead) gh pr edit $PR --add-reviewer "@org/security-team" ;;
        backend-lead)  gh pr edit $PR --add-reviewer "@org/backend-team" ;;
        tech-lead)     gh pr edit $PR --add-reviewer "@org/tech-leads" ;;
        frontend-lead) gh pr edit $PR --add-reviewer "@org/frontend-team" ;;
        dba)           gh pr edit $PR --add-reviewer "@org/dba" ;;
        devops)        gh pr edit $PR --add-reviewer "@org/devops" ;;
    esac
done
```

## CI Integration (GitHub Actions)

Suggested CI checks from `pr_auto_label.py` can feed into your CI pipeline:

```yaml
name: PR Auto-Checks
on:
  pull_request:
    types: [opened, synchronize, reopened]

jobs:
  auto-label-and-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Auto-label PR
        run: |
          FILES=$(git diff --name-only origin/main...HEAD | tr '\n' ',')
          STATS=$(git diff --shortstat origin/main...HEAD | awk '{print $4","$6}')

          LABELS=$(python3 team-coordination/scripts/pr_auto_label.py \
            --changed-files "$FILES" \
            --diff-stats "$STATS" \
            --format json | jq -r '.labels[]')

          for label in $LABELS; do
            gh pr edit ${{ github.event.pull_request.number }} --add-label "$label"
          done
        env:
          GH_TOKEN: ${{ github.token }}
```

## PR Template Installation

```bash
# Copy PR template to repo
mkdir -p .github
cp ~/.hermes/skills/software-development/team-coordination/templates/github-pr-template.md \
   .github/PULL_REQUEST_TEMPLATE.md
```
