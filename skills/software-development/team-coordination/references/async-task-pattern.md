# Cross-Session Async Task Pattern

How to run long-lived multi-agent pipelines across Hermes sessions using cron jobs.

## Problem

`delegate_task` runs synchronously inside the parent session. If the parent
session ends (user sends `/stop`, `/new`, or closes the terminal), ALL child
subagents are cancelled with `status='interrupted'` and their work is discarded.

This makes it impossible to run pipelines that take longer than a single session
(30+ minutes) or need to survive the user going offline.

## Solution: Cron Job + delegate_task Hybrid

Use Hermes `cronjob` as the durable dispatcher, with subagents running inside
the cron session. The cron job persists state to `.hermes/state/` so the user
can resume from where it left off.

### Architecture

```
User session                    Cron session (background)
══════════════                  ═══════════════════════════
                                
1. User writes plan.json        
   to .hermes/state/            
                                
2. User creates cron job ──────→ 3. Cron fires: reads plan.json
   (one-shot, 30s delay)           spawns parallel subagents
                                   writes task results to state/
                                   runs cross-task validation
                                   writes review verdicts
                                
4. User checks dashboard ←───── 5. Cron completes
   team_dashboard.py               sends notification to user
   picks up where cron left off
```

### Step-by-Step

#### 1. Prepare the plan (user session)

```bash
# Create the plan as usual
# task-planning produces .hermes/state/plan.json with tasks T1-T3
```

#### 2. Create the one-shot cron job

```
cronjob(action='create',
  name='run-multi-agent-pipeline',
  schedule='2026-06-11T15:00:00',  # or '+30s' for immediate
  repeat=1,
  prompt='''Load autonomous-multi-agent.
Read .hermes/state/plan.json from /absolute/path/to/project.
Execute Phase 1a-6:
1. Run dependency_resolver.py
2. Spawn parallel subagents for phase-1 tasks via delegate_task
3. Collect results, run cross-task validation
4. Run dual-review
5. Execute dependency tasks
6. Run final-verification
Save all artifacts to .hermes/state/.
Report summary when done.''',
  skills=['autonomous-multi-agent'],
  workdir='/absolute/path/to/project',
  profile='default'
)
```

#### 3. Monitor progress (user session, while cron runs)

```bash
# Check live status
python3 team-coordination/scripts/team_dashboard.py --watch 30

# Or check specific tasks
ls -la .hermes/state/tasks/
```

#### 4. Resume after cron completes (new user session)

```bash
# Load the engineering-workflow-router to find earliest unresolved gate
# It reads .hermes/state/ and determines next step
# Continue from where cron left off
```

### Recurring Cron for Continuous Integration

For projects needing continuous multi-agent CI (e.g., every push triggers
parallel validation):

```
cronjob(action='create',
  name='ci-multi-agent-validator',
  schedule='*/10 * * * *',   # every 10 minutes
  prompt='''Poll for new commits on main.
If new commits found since last run:
  Run autonomous-multi-agent pipeline for changed modules.
  Post results to team channel.
If no new commits: silent exit.''',
  skills=['autonomous-multi-agent'],
  workdir='/path/to/repo',
  no_agent=False  # LLM-driven — needs to reason about what changed
)
```

### Notification Integration

Pair with `review_notifier.py` as a watchdog cron job:

```
cronjob(action='create',
  name='review-watchdog',
  schedule='every 1h',
  script='team-coordination/scripts/review_notifier.py',
  no_agent=True,  # Script-only — just runs the checker
  workdir='/path/to/repo'
)
```

When the script exits non-zero (urgent reviews >4h waiting), the cron system
delivers the stdout as an alert to the user.

### Limitations

1. **No subagent nesting.** Even in cron, max_spawn_depth=1 applies.
2. **Isolation.** Cron sessions have their own terminal state — no access to
   venvs or env vars set in the user's session unless configured in the profile.
3. **Plan must be complete.** The cron job cannot ask clarifying questions.
   All task boundaries must be explicit before dispatch.
4. **Absolute paths required.** `context` and `workdir` must use absolute paths.

## When to Use Each Pattern

| Scenario | Pattern |
|----------|---------|
| <15min, user present | `delegate_task` (synchronous) |
| 15-60min, user may leave | One-shot cron job |
| Ongoing CI validation | Recurring cron job |
| Review reminder | Script-only watchdog cron |
| Complex debugging | User session (needs interactive clarify) |
