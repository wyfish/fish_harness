# Compact Lane Context — Selected Subset

## Role

A compact handoff preserves **only the selected route's needed canon**, not a generic all-routes gate sequence. No fixed token-saving claim.

## Enter When

Route/mode and authority are already known; the packet can stay self-contained without hiding evidence, approval or resume conflicts.

## Construct the Packet

Read the selected route object, applicable mode and classification/resume policy from `workflow-shared-references/references/route-contracts.json`. Copy required gate IDs/order, review cardinality, level and active stage artifacts **verbatim from that object**; do not paste the entire registry or every gate template.

```text
route: <selected route>
phase: <actual controller phase>
stage: classification | implementation | release | exit
mode: <applicable registered mode>
lane_id: <actual lane>
canonical_artifact/revision: <current authority>
approval: <current source/state, or specific gap>
waiver: <applicable structured ref, or none>
candidate_root/state_dir: <absolute paths>
candidate_fingerprint: <canonical whole-tree fingerprint>
required_gates: <selected JSON gates plus applicable preserved overlays>
active_gate: <earliest unresolved gate>
evidence_refs: <exact state-relative JSON/output refs needed here>
blocked_by: <real gap or none>
next: <one lawful next action>
```

Minimum safety floor: acceptance and scope/non-goals; current authority; commands/check targets; explicit execution refs; immutable candidate during review; actual role independence; parent spot-check; truthful gap/timeout; resume lineage. Include only the top relevant pitfalls, but never delete a safety clause material to the task.

## Examples of Subsetting

- fast: assessed eligibility + normal L1/ultra L0 + engage/record + bound local execution + inline verification. No spec/plan/independent/dual/final skill.
- lean/full: current spec/plan, required one/two independent reviewers with all four evidence classes, acceptance/quality and separate delegated final verification. Include full TDD or applicable waiver, and the baseline rule at the selected level (L3 and above only).
- hotfix: incident/owner/mitigation, brief/waiver, dual-review then fix closed at L2, deploy/rollback carrying L4 (or an explicit deferral), 24h obligation; include AI eval/safety/data/rollout when production AI changes.
- ai_release: active composite phase and preceding bound outputs, registered data skip/conditional waiver and implementation obligations, L4 exit.
- exploratory/investigation/audit: respective evidence-backed decision/report/handoff, not implementation gate templates. Audit remains read-only.

These are examples, **not** a replacement registry. Resume every lane at earliest unresolved gate; checkpoint COMPLETE, current HEAD or cached PASS does not establish all gate truth. Candidate edits invalidate prior coverage.

## Pitfalls

1. Copying a universal spec→plan→review→final chain into fast or report-only routes.
2. Compacting away approval/waiver, refactor file limits, overlays or missing evidence.
3. Prose PASS substituted for resolved execution JSON; local evidence is not platform attestation.

## Do Not

- treat compact mode as an exemption from the selected contract
- load all routes/shared canon to build a one-lane packet
- hide stale/conflicted authority or make gates PASS from task completion flags
