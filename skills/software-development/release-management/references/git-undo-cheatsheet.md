# Git Undo Cheatsheet

> Moved from the `git-revert-workflow` skill (v3.3.0). This reference is loaded on-demand by `release-management` and `systematic-debugging`.

## Safety Rules

1. **Never `git reset --hard` on a shared branch without confirming no one else has pulled.**
2. **Always check `git status` and `git log --oneline -5` before destructive operations.**
3. **Create a backup branch before risky undo operations:** `git branch backup/$(date +%Y%m%d-%H%M%S)`
4. **Pushed commits should use `git revert`, not `git reset`, to preserve history for collaborators.**

## Undo Operations

### Undo Last N Local Commits (Keep Changes)

```bash
# Undo last 3 commits, keep changes as unstaged
git reset HEAD~3

# Undo last 3 commits, keep changes as staged
git reset --soft HEAD~3
```

### Undo Last N Local Commits (Discard Changes)

```bash
# WARNING: discards all changes from last 3 commits
git reset --hard HEAD~3
```

### Revert a Specific Pushed Commit

```bash
# Safest: creates a new commit that undoes the target
git revert <commit-hash>

# Revert a merge commit (must specify which parent to keep)
git revert -m 1 <merge-commit-hash>
```

### Unstage a File

```bash
git reset HEAD -- path/to/file
git restore --staged path/to/file   # Git 2.23+
```

### Discard Unstaged Changes in a File

```bash
git checkout -- path/to/file
git restore path/to/file            # Git 2.23+
```

### Discard ALL Local Changes (Nuclear Option)

```bash
# WARNING: discards all unstaged changes and untracked files
git reset --hard HEAD
git clean -fd
```

### Recover from a Bad Merge

```bash
# Abort merge in progress, return to pre-merge state
git merge --abort

# If already committed the bad merge:
git reset --hard HEAD~1    # local only
git revert -m 1 HEAD       # pushed to remote
```

### Recover from a Bad Rebase

```bash
# Abort interactive rebase in progress
git rebase --abort

# If rebase completed but was wrong, use reflog:
git reflog
git reset --hard HEAD@{N}   # where N is the state before rebase
```

### Find and Recover Lost Commits

```bash
# Show all recent HEAD movements (including "lost" commits)
git reflog

# Recover a lost commit to a new branch
git branch recovered-branch <lost-commit-hash>

# Recover a deleted branch
git checkout -b recovered-branch <last-commit-hash>
```

## Decision Tree

| Situation | Command | Safe for Pushed? |
|-----------|---------|------------------|
| Undo local commits, keep changes | `git reset HEAD~N` | Yes (haven't pushed yet) |
| Undo local commits, discard changes | `git reset --hard HEAD~N` | Yes (haven't pushed yet) |
| Undo pushed commits | `git revert <hash>` | Yes (creates new commit) |
| Unstage a file | `git restore --staged <file>` | Always safe |
| Discard file changes | `git restore <file>` | Always safe (local only) |
| Abort bad merge in progress | `git merge --abort` | Always safe |
| Recover lost work | `git reflog` + `git checkout -b` | Always safe |
| Nuclear reset to remote | `git reset --hard origin/main` | Only if no local-only work |

## Pre-Undo Checklist

Before any destructive undo, run:

```bash
git status
git log --oneline -5
git stash list          # any stashed changes?
```

If undoing pushed commits, also:

```bash
git fetch origin
git log origin/main..HEAD --oneline   # what will be undone
```

## Recovery Verification

After undo, confirm:

- [ ] `git status` is clean (or shows expected state)
- [ ] `git log --oneline -3` shows expected history
- [ ] Tests pass: run the project's test suite
- [ ] If pushed: `git push --force-with-lease` (only for reset, not revert)
- [ ] Notify collaborators if force-pushing a shared branch

## Pitfalls

1. **Using `git reset --hard` on pushed commits without `--force-with-lease`.** This creates a divergent history. Use `git revert` for pushed commits; use `--force-with-lease` only when you're certain no one else has pulled.

2. **Reverting a merge commit without specifying `-m`.** Merge commits have multiple parents. Always specify `-m 1` (keep first parent, usually main) or `-m 2`.

3. **`git reset HEAD~N` when N is wrong.** Before running, confirm the count: `git log --oneline -N`. One off-by-one error can undo work you wanted to keep.

4. **Forgetting `git stash pop` or `git stash list`.** Stashed changes survive resets. A "clean" state after undo might have hidden stashes.

5. **`git clean -fd` removing important untracked files.** Files not tracked by git (config, .env, data) are deleted permanently. Always run `git clean -n` (dry-run) first.

## Do Not

- `git reset --hard` on pushed commits without confirming it's the right approach
- Force-push to `main` or shared branches without team coordination
- Discard local changes without checking `git stash list` first
- Revert a merge commit without `-m` flag
- Run `git clean -fd` without `git clean -n` (dry-run) first
