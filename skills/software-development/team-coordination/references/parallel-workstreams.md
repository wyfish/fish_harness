# Parallel Workstreams

When multiple team members execute independent tasks from the same plan:

## Communication Minimums

- **Daily standup** (async is fine): what I did, what I'm doing, what's blocking me
- **Task status update** when a task moves between states:
  ```
  T2: Frontend export button
  Status: in_progress → ready_for_review
  Branch: feature/csv-export-ui
  PR: #145
  Reviewer: @alice
  ```
- **Blocker flag** when a task cannot proceed:
  ```
  T3: BLOCKED
  Reason: waiting for T1 API contract to be finalized
  Blocking since: 2025-06-15 14:00
  Expected resolution: end of day
  ```

## Preventing Toe-Stepping

Before starting implementation on any file:
```bash
# Check if anyone else is working on it
git log --since="1 day ago" --oneline -- path/to/file.py

# Check open PRs touching this file
gh pr list --search "path/to/file.py" --state open
```

If someone else recently touched the same file, coordinate before modifying it.
