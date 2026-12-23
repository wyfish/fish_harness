# Merge Conflict Resolution

When two developers' branches conflict:

## Prevention (before conflict)
- Pull/rebase from `main` before starting work each day
- Keep branches short-lived (<24 hours)
- Communicate when touching the same files

## Resolution (when conflict happens)

```bash
# Developer whose branch merges second resolves the conflict
git fetch origin main
git rebase origin/main
# Conflict markers appear:
# <<<<<<< HEAD (your changes)
# =======
# >>>>>>> (main's changes)

# Resolve each conflict, then:
git add <resolved-files>
git rebase --continue
```

**Conflict resolution rules:**
- Second merger resolves. Don't ping the first merger to "fix their code."
- If the resolution is non-obvious (>2 affected functions), ping the first merger for a quick call.
- After resolving, re-run tests. A conflict-free merge can still break behavior.
- Never force-push to `main` or shared branches.
