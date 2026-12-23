# Dimension Gap Remediation Playbook

Use this when Track C (Commercial Readiness Evaluation) identifies dimensions
scoring ≤90. The playbook systematises the process of analysing gaps, designing
fixes, implementing them, and re-scoring — turning a score report into an
actionable hardening plan.

## Trigger

Apply when any dimension in Track C scores ≤90:

| Score | Band | Action |
|-------|------|--------|
| 90 | Barely commercial-grade | Investigate threshold gaps |
| 75-89 | Near commercial | Fix minor gaps before broader rollout |
| <75 | Not yet commercial | Fix critical gaps first (Track A + B first) |

## Priority Tiers (P1 → P2 → P3)

When multiple dimensions score ≤95, prioritize fixes by **impact × effort**:

| Tier | Impact | Effort | Typical scope | Example |
|------|--------|--------|---------------|---------|
| P1 | High (weight ≥0.10 or easy +3−5 points) | Low (single file: template, doc, script) | Missing doc, one new script | English QUICKSTART, PR template |
| P2 | Medium (core capability gap) | Medium (new script + skill section updates) | New automation, new enforcer flag | SLA tracker, DAG resolver |
| P3 | Lower (specialized or deep infra) | High (multi-skill restructuring) | New integration, architecture change | OTEL patterns, real-time messaging |

**Rule:** Always complete P1 before starting P2. P1 items are high-leverage — a single template or doc can unlock +3−5 points. P2 items require new scripts with verification. P3 items are for the 95→96+ stretch.

## Process

### Step 1: Decompose the dimension

Read the dimension's sub-dimensions from
`references/commercial-readiness-evaluation.md`. Map each sub-dimension to
concrete pack capabilities.

Example — Collaboration (88/100):

| Sub-dimension | What exists | Gap |
|---------------|-------------|-----|
| Branch strategy | Documented in team-coordination | No CI-enforceable naming check |
| Human review delegation | Dual-review gate exists | No automated escalation for sensitive tasks |
| Task ownership | Subagent-driven-development has packet model | No cross-team ownership protocol |
| Conflict resolution | Merge docs in team-coordination | Template-based resolution guide missing |
| Parallel work | autonomous-multi-agent, delegate_task | Works well — no gap |

### Step 2: Design the narrowest fix

For each gap, pick the cheapest remediation path:

| Gap type | Cheapest fix | Example |
|----------|-------------|---------|
| Missing reference/doc | Add a template or reference file | Alerting threshold template |
| Missing script check | Extend existing enforcer | security_enforcer.py --deps |
| Missing CI gate | Add CI step template | Branch naming compliance script |
| Missing automation | Add CLI flag to existing script | security_enforcer.py --sla |
| Missing user guidance | Add prompt template | One-shot validation prompt |

Prioritise fixes that:
1. Are **reusable** across projects (templates, scripts) not one-off patches
2. **Integrate** with existing enforcers and gates (extend, don't add new islands)
3. Are **verifiable** by an automated check (add a flag or step, not just prose)

### Step 3: Implement

For each fix:
1. Create the file under the owning skill's `templates/`, `references/`, or `scripts/`
2. Patch the SKILL.md's Templates/References section to point to the new file
3. Ensure the new capability integrates with an existing enforcer or gate

### Step 4: Re-score

Re-calculate the dimension score using the rubric from commercial-readiness-evaluation.md.
Update `last-known-acceptance-status.md` with new scores and delta notes.

### Step 5: Verify integrity

Run `./scripts/run-pack-audit.sh` once. Verify the fix did not break any pack-local control; do not repeat runner-owned reference/template/pytest constituents.
Update external docs that reference pack metrics:

1. Update `last-known-acceptance-status.md` with scope-separated dimension assessments and delta notes; do not calculate one composite score
2. Run `sync-external-docs.py` (or manually patch) the external documentation files:
   - `ai_tools/software-development-quickstart.md` and `ai_tools/software-development-quickstart.zh-CN.md` — measured-inventory header, version, scope-separated assessments
   - `ai_tools/software-development-training-manual.md` and `ai_tools/software-development-training-manual.zh-CN.md` — measured-inventory header, version, scope-separated assessments, new capability descriptions
3. If pack version bumped, update version string in ALL external doc locations (title line + status table + conclusion)
4. Verify consistency: `python3.11 scripts/sync-external-docs.py --check` must pass for all four maintained documents

## Common Gap-Recipe Mappings

| ≤90 dimension | Common root cause | First fix | Second fix |
|---------------|-------------------|-----------|------------|
| Collaboration | No human oversight in gate chain | Add human-oversight-checklist template | Add branch strategy CI compliance |
| Security | Dep scanning not automated | Extend security_enforcer.py with --deps | Add SLA template + --sla flag |
| Observability | No alert thresholds or tracing examples | Add alerting-reference template | Add OTEL integration example |
| Onboarding | No quick validation path | Add one-shot validation prompt | Integrate project creation into bootstrap |

## Pitfalls

1. **Fixing all dimensions at once.** Each dimension needs focused analysis.
   Fix the lowest first (Collaboration 88 → others) — they compound.

2. **Adding scripts without enforcer integration.** A standalone script that
   nobody runs is documentation, not automation. Integrate with the existing
   gate (dual-review, final-verification) or add a `--flag` to an enforcer.

3. **Forgetting SKILL.md patches.** A template file that no SKILL.md references
   is invisible to future agents. Add a one-line pointer in the Templates or
   References section of the owning skill.

4. **Score inflation without re-running Track B.** Bumping scores from
   template additions is valid only if the methodology itself didn't change.
   If you added new gates or changed gate ordering, rerun Track B first.

## Example Output

```text
## Track C: Commercial Readiness — 95.0/100

P1 (completed):
  Onboarding 90→94: English QUICKSTART.md + enhanced bootstrap (+4)
  Collaboration 92→95: PR auto-label + template + CI integration (+3)

P2 (completed):
  Security 93→95: SLA tracker + periodic scan CI (+2)
  Multi-Agent Deps 80→88: DAG resolver + cross-phase deps (+8)
  Multi-Agent Safety 85→90: Runtime lock-based conflict detection (+5)

Multi-agent composite: 84→86 (+2)
Phase: 3 (Scale) → trending toward Phase 4 (Enterprise, 96+)

P3 (remaining for 96+):
  Observability 94→96: OTEL integration patterns
  Multi-Agent State Sharing 83→88: Real-time messaging channel
```