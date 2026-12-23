# Branch Strategy Reference

## Trunk-Based Development (recommended)

Default strategy for packs using this workflow. Keeps branches short-lived (<24h) and merges frequent.

```
main ←── feat/xxx (short-lived, <24h)
  │
  ├── feat/csv-export  →  PR → reviews → merge → delete
  ├── fix/null-pointer  →  PR → reviews → merge → delete
  └── hotfix/payment    →  PR → urgent review → merge → delete
```

### Naming Convention
```
feat/<short-description>     # New feature
fix/<bug-description>        # Bug fix
hotfix/<issue-description>   # SEV0/SEV1 production fix
chore/<description>          # Maintenance, deps, tooling
docs/<description>           # Documentation only
```

### Rules
- Branch from `main` always.
- Max branch lifetime: 24 hours (trunk-based) or 3 days (Git Flow).
- Rebase before merge: `git rebase main` (no merge commits in feature branches).
- Delete after merge.

## Git Flow (for formal release cycles)

```
main ────●──────────●──────────●─────────
          \        / \        / \
develop    ●──────●   ●──────●   ●──────
             \    /     \    /
feature       ●──●       ●──●
```

Use when projects have scheduled releases, release candidates, or hotfix-only-to-main requirements.

## Compliance Check (CI Gate)

Add this to `.github/workflows/ci.yml`:

```yaml
- name: Branch name compliance
  run: |
    BRANCH="${GITHUB_HEAD_REF:-${GITHUB_REF#refs/heads/}}"
    if ! echo "$BRANCH" | grep -qE '^(feat|fix|hotfix|chore|docs)/'; then
      echo "❌ Branch name '$BRANCH' does not follow convention"
      echo "   Allowed: feat/, fix/, hotfix/, chore/, docs/"
      exit 1
    fi
    echo "✓ Branch name '$BRANCH' follows convention"
```

## See Also

- `team-coordination/SKILL.md` for multi-developer workflows
- `release-management/references/git-undo-cheatsheet.md` for safe undo patterns
- `ci-cd-integration/SKILL.md` for CI pipeline setup