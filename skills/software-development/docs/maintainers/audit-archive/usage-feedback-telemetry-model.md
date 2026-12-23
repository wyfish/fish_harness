# Usage Feedback and Telemetry Model

Use this model to improve the pack from real usage without collecting sensitive code or customer data.

## Purpose

Track workflow friction, routing corrections, missing evidence patterns, and over/under-ceremony signals so the pack can be simplified where safe and strengthened where needed.

## Privacy Rule

Do not collect source code, secrets, customer data, proprietary requirements, stack traces with PII, or full prompts. Capture only workflow metadata and anonymized notes.

## Event Schema

```yaml
event_id: <uuid>
timestamp: <ISO-8601>
team_or_profile: <anonymous label>
pack_version: <version>
event_type: route_decision | route_correction | gate_blocker | verification_gap | review_rework | skill_load | incident_workflow | adoption_feedback
route_initial: fast | exploratory | investigation | lean | full | hotfix | ai_release | audit | unknown
route_final: fast | exploratory | investigation | lean | full | hotfix | ai_release | audit | unchanged
skills_used: [claw-inspired-operator, ...]
trigger_summary: <non-sensitive one-line workflow description>
blocker_label: <shared fault taxonomy label, if any>
evidence_gap_type: test | review | docs | runbook | screenshot | deploy | security | compliance | ai_eval | data_quality | other | none
outcome: completed | not_yet_complete | rerouted | blocked | abandoned
friction_score: 1-5
notes_redacted: <optional non-sensitive note>
```

## Useful Metrics

| Metric | Why it matters |
|--------|----------------|
| Route correction rate | High rate means router examples or boundaries are unclear. |
| Fast-to-lean/full upgrades | Detects unsafe fast defaulting. |
| Verification gap frequency | Shows which evidence types need better templates. |
| Review rework rate | Shows task size or acceptance ambiguity problems. |
| Skill load count per task | Indicates efficiency/context overhead. |
| Gate blocker labels | Shows recurring missing artifact/readiness faults. |
| Adoption friction score | Helps prioritize onboarding improvements. |

## Collection Options

### Manual lightweight log

Create `docs/maintainers/workflow-feedback-log.md` and append one row per notable workflow.

```markdown
| Date | Pack | Route initial→final | Skills | Outcome | Friction 1-5 | Gap/blocker | Note |
|------|------|---------------------|--------|---------|--------------|-------------|------|
| 2026-05-14 | v2.5.1 | fast→lean | router, lean, review, verify | completed | 2 | none | fast boundary was clear after router example |
```

### Repo-local JSONL

Store redacted events under `.hermes/telemetry/workflow-events.jsonl` when the team accepts local logging.

### Commercial pilot feedback

For customer-facing pilots, collect only aggregate metrics and qualitative friction notes. Do not ask customers to send proprietary prompts or code.

## Review Cadence

- Solo/internal prototype: review after 10 completed tasks.
- Small team: review weekly during first month, then monthly.
- Enterprise pilot: review after each pilot milestone and before process rollout.

## Improvement Rules

- If route correction rate is high, improve router examples before adding new skills.
- If verification gaps repeat, improve evidence templates before relaxing gates.
- If skill load count is high for fast tasks, improve compact/ultra-small path boundaries.
- If review rework is high, improve task-planning boundaries and acceptance wording.
- If users bypass gates, improve onboarding and operator dispatch clarity; do not remove gates first.

## Do Not

- collect source code or secrets as telemetry
- optimize only for fewer steps when evidence quality is dropping
- treat a single frustrating task as proof the methodology is wrong
- add new skills before checking whether an existing skill needs clearer triggers
