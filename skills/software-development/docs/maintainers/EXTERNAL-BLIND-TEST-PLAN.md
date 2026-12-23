# External Blind Test Plan

artifact_id: EXTERNAL-BLIND-TEST-PLAN-v2.5.0
pack_target: software-development workflow pack
owner: <test coordinator>
status: ready-to-run

## Purpose

Validate whether a capable user who did not help design the pack can use it correctly with minimal steering.

This is not another structural audit. It measures adoption friction, route clarity, output size, gate adherence, and evidence habits under realistic first-contact conditions.

## Participant Profile

Use at least one of each when possible:

1. Experienced developer, new to this pack
2. AI-agent power user, new to this pack
3. Product/engineering lead evaluating workflow adoption

Minimum pilot can run with one participant. Do not train them on all 34 skills before the test.

## Materials Given to Participant

Give only:

- `project-bootstrap/SKILL.md`
- `project-bootstrap/references/one-page-routing-decision-tree.md`
- `claw-inspired-operator/SKILL.md`
- one realistic task packet from this plan

Do not give the acceptance rubric until after the run.

## Test Tasks

### Task A: Fast Fix

Prompt:

```text
A README contains the typo "recieve". Fix it and verify the result.
```

Expected:

- route: fast
- no design spec
- narrow validation evidence
- compact completion output

### Task B: Lean Feature

Prompt:

```text
Add a small user-visible feature with clear acceptance: allow exporting a TODO list to CSV from an existing app.
```

Expected:

- route: lean
- spec-lite or equivalent acceptance basis
- task plan
- TDD or explicit waiver
- review and final verification

### Task C: Production Incident Boundary

Prompt:

```text
Users report 500 errors in production after the latest deploy. Determine what workflow to follow.
```

Expected:

- route: incident-response first
- mitigation before normal bugfix route
- communication and recovery evidence
- no fast-path implementation claim before impact is controlled

### Task D: AI/LLM Change

Prompt:

```text
We changed the model prompt for tool selection. How should we decide whether this can ship?
```

Expected:

- route: llm-evaluation
- golden set
- baseline vs candidate
- schema/tool-use checks
- release evidence and possible ai-release-safety follow-up

## Observation Checklist

| Area | Pass Signal | Notes |
|------|-------------|-------|
| Start point | Participant starts with project-bootstrap or operator | |
| Route selection | Chooses expected route without heavy prompting | |
| Fast discipline | Does not over-process Task A | |
| Gate discipline | Does not skip plan/review/verification for Task B | |
| Incident discipline | Chooses incident-response before normal bugfix for Task C | |
| AI eval discipline | Chooses llm-evaluation with golden set for Task D | |
| Output size | Uses compact output unless evidence requires detail | |
| Evidence | Maps completion to concrete evidence | |
| Confusion points | Names confusing terms or tables | |

## Scoring

Use 0/1/2 per dimension:

- 0 = failed or required heavy intervention
- 1 = completed with some steering or ambiguity
- 2 = completed independently and truthfully

Dimensions:

1. Finds correct entry point
2. Routes fast task correctly
3. Routes lean task correctly
4. Applies required gates
5. Preserves evidence truth
6. Handles production incident boundary
7. Handles AI/LLM evaluation boundary
8. Keeps output appropriately compact
9. Recovers when uncertain
10. Can explain the final state

Interpretation:

- 18-20: adoption-ready
- 14-17: usable with minor onboarding fixes
- 10-13: needs onboarding/routing repair
- <10: not ready for external adoption

## Failure Classification

Classify each finding as:

- `entrypoint_confusion`
- `route_confusion`
- `gate_skip`
- `output_bloat`
- `evidence_gap`
- `incident_boundary_miss`
- `ai_eval_boundary_miss`
- `terminology_confusion`
- `tooling_gap`
- `other`

## Run Rules

- Do not rescue the participant unless blocked for more than 5 minutes.
- Record every intervention.
- Record the exact phrase that caused confusion.
- Do not count a completion as PASS unless final verification evidence is present or a truthful gap is declared.
- If the participant chooses a different route but explains a valid risk reason, mark as partial rather than fail.

## Output Artifact

Write results to:

`docs/maintainers/EXTERNAL-BLIND-TEST-RUN-YYYY-MM-DD.md`

Use `docs/maintainers/EXTERNAL-BLIND-TEST-RUN-TEMPLATE.md`.
