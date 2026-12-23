# Branching Strategy

## Trunk-Based Development (recommended for most teams)

Short-lived feature branches off `main`. Merge at least daily.

```text
main
  ├── feature/add-csv-export     (lives <1 day)
  ├── fix/payment-duplicate      (lives <1 day)
  └── chore/upgrade-deps         (lives <1 day)
```

**Rules:**
- Branch off `main`, merge back to `main` within 24 hours
- Rebase before merge: `git fetch origin main && git rebase origin/main`
- Squash-merge to keep main history clean
- Feature flags for work that spans >1 day (merge the flag code, toggle off)

**Branch naming:**
```
feature/<slug>    — new capability
fix/<slug>        — bug fix
chore/<slug>      — dependency updates, refactors, tooling
docs/<slug>       — documentation only
release/v<semver> — release preparation
hotfix/<slug>     — urgent production fix (branches off main, merged to main + release branch)
```

## Git Flow (for teams with formal release cycles)

```text
main        — production releases only
develop     — integration branch
feature/*   — branches off develop, merges back to develop
release/*   — branches off develop, merges to main + develop
hotfix/*    — branches off main, merges to main + develop
```

Use only when releases are infrequent (<weekly) and need formal QA gates.

**Recommendation:** start with trunk-based. Graduate to Git Flow only if you have a release manager and formal QA.
