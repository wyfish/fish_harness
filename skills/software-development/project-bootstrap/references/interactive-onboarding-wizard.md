# Interactive Onboarding Wizard

A self-guided Q&A flow for new users. Answer each question and follow the recommendation. No prior knowledge of the pack required.

---

## Step 1: What are you trying to do?

**A.** Fix a bug in existing code → Go to **Path A: Bug Fix**
**B.** Add a small, well-understood feature → Go to **Path B: Small Feature**
**C.** Build a complex feature with design decisions → Go to **Path C: Full Feature**
**D.** Explore an uncertain technical direction → Go to **Path D: Exploration**
**E.** Urgent production fix (site is down) → Go to **Path E: Hotfix**
**F.** Release an AI/LLM change (model, prompt, agent) → Go to **Path F: AI Release**
**G.** Coordinate multiple developers on one feature → Go to **Path G: Team**

---

## Path A: Bug Fix

### Q: How many files/surfaces does the fix touch?

**One file, one behavior** → Route: **fast**
```
Load: claw-inspired-operator → fast-path-execution
Flow:  implement fix → TDD (RED→GREEN) → verify locally → done
Time:  ~15-30 min
```

**One file, multiple behaviors** or **2-3 related files** → Route: **lean**
```
Load: claw-inspired-operator → lean-disciplined-execution
Flow:  short spec → implement → dual-review → final-verification
Time:  ~1-3 hours
```

### Q: Does the fix involve security, auth, payment, or data mutation?

**Yes** → Human review is **mandatory** even for fast path.
```
Add: team-coordination (Human Code Review section)
```

**No** → Agent review is sufficient.

---

## Path B: Small Feature

### Q: Is the feature boundary clear and unambiguous?

**Yes, acceptance criteria are obvious** → Route: **lean**
```
Load: claw-inspired-operator → lean-disciplined-execution
Flow:  lean spec stub → task plan → implement (TDD) → dual-review → final-verification
Time:  ~2-6 hours
```

**No, some design ambiguity exists** → Route: **lean** with short spec
```
Add: design-spec (short-spec mode)
Flow:  short spec → lean spec stub → task plan → implement → dual-review → verify
```

### Q: Does the feature span frontend + backend?

**Yes** → Split into independent tasks. Consider **multi-agent** mode:
```
Load: autonomous-multi-agent
Flow:  Coordinator plans → spawns Agent-A (backend) + Agent-B (frontend) in parallel
      → collect results → dual-review → final-verification
```

**No** → Single-agent execution is fine.

---

## Path C: Full Feature

### Q: Are there competing design approaches?

**Yes** → Full `design-spec` required.
```
Load: claw-inspired-operator → design-spec → task-planning
      → lean-disciplined-execution or subagent-driven-development
      → dual-review → final-verification
Time:  ~1-3 days
```

**No, design is already clear (e.g., user provided explicit spec)** → Use **spec-shortcut mode**:
```
Load: design-spec (spec-shortcut: skip full options exploration)
Flow:  adopt canonical input → task-planning → implement → review → verify
```

### Q: Are there 2+ clearly independent subtasks?

**Yes** → Use **multi-agent**:
```
Load: autonomous-multi-agent
The Coordinator handles the 6-phase pipeline automatically.
```

---

## Path D: Exploration

### Q: Is the uncertainty about feasibility, approach, or impact?

**Feasibility** (can we even do this?) → Route: **exploratory**
```
Load: claw-inspired-operator → exploratory-spike-execution
Flow:  time-boxed experiment → result (VALIDATED/DISCARDED) → reroute to lean/full
```

**Approach** (which way is better?) → Route: **exploratory** or fast with spike
```
Create a small spike to compare 2-3 approaches, then reroute.
```

### Q: After the spike, did you learn enough to decide?

**Yes, approach is clear** → Reroute to lean or full.
**No, still uncertain** → Another spike or escalate to design discussion.

---

## Path E: Hotfix

### Q: Is this SEV0 (entire service down) or SEV1 (critical path broken)?

**Yes** → Route: **hotfix**
```
Load: claw-inspired-operator → hotfix-execution
Flow:  mitigate first → fix → dual-review → final-verification at L2 → deploy with L4 verification (or an explicit deferred 24h obligation)
Note:  TDD waived but carries 24-hour regression test obligation.
       Serial execution only — no parallel work.
```

**No, it's a regular bug during business hours** → Use Path A (bug fix).

---

## Path F: AI Release

### Q: What kind of AI change?

**Model switch** (new model version/provider) → Route: **ai_release** (Phase 1: Evaluate)
```
Load: ai-product-release → llm-evaluation
Flow:  golden set eval → baseline vs candidate → judge calibration → gate decision
```

**Prompt change** (new system prompt or tool instructions) → Route: **ai_release** (Phase 1: Evaluate)
```
Load: ai-product-release → llm-evaluation
Flow:  A/B compare on golden set + regression check on safety cases
```

**Agent behavior change** (new skills, tool changes) → Route: **ai_release** (full 5-phase)
```
Load: ai-product-release
Flow:  Evaluate → Gate → Data → Rollout (canary) → Verify
```

---

## Path G: Team Coordination

### Q: How many developers?

**2-3** → Simple coordination. Use `team-coordination` for branch strategy + review delegation.
**4+** → Use the team dashboard template (`templates/team-dashboard-template.md`) for visibility.

### Q: Are multiple developers implementing simultaneously?

**Yes, on independent tasks** → Use `autonomous-multi-agent` or manual parallel lanes.
**Yes, on overlapping surfaces** → Serialize. Use feature flags to merge early.

### Q: Is there a designated tech lead?

**Yes** → Lead handles routing, spec approval, final-verification.
**No** → Rotate these responsibilities per feature.

---

## Quick Decision Matrix

| Situation | Route | Entry Skill | Time |
|-----------|-------|-------------|------|
| One-file typo/config fix | fast | fast-path-execution | 15 min |
| Bug in 2-3 related files | lean | lean-disciplined-execution | 1-3 hr |
| New feature with clear scope | lean | lean-disciplined-execution | 2-6 hr |
| New feature with design ambiguity | full | design-spec → task-planning | 1-3 days |
| Uncertain technical direction | exploratory | exploratory-spike-execution | 2-4 hr |
| Production down | hotfix | hotfix-execution | <2 hr |
| AI model/prompt change | ai_release | ai-product-release | 1-5 days |
| Multi-developer feature | team | team-coordination | 1-3 days |

---

## First Load

For any path, always start with:

```
Load the software-development skill pack.
I need to: <describe your task in one sentence>.
```

The operator (`claw-inspired-operator`) will route you to the right lane automatically.

---

## After Your First Feature

1. Check the pack health: `python3 workflow-shared-references/scripts/check_references.py --quick`
2. Sync external docs: `python3 scripts/sync-external-docs.py --apply`
3. Review `workflow-pack-acceptance-suite/templates/complex-acceptance-cases.md` for advanced scenarios
