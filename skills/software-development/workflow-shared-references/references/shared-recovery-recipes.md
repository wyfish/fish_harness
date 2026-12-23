# Shared Recovery Recipes

Documents controller-guided recovery procedures for common failure scenarios. Each recipe specifies concrete steps, max attempts, and escalation policy. Recovery attempts are logged to a structured ledger for auditability.

The controller executes authorized actions; `recovery_ledger.py` records results, it does not execute recipes or install an automatic recovery engine.

## Failure Scenarios

7 scenarios with known recovery recipes:

| Scenario | Trigger | Fault Class |
|----------|---------|-------------|
| `stale_approval` | Design materially edited post-approval | `approval_stale` |
| `stale_review` | Code changed after review verdict | `review_stale` |
| `packet_stale` | Task packet basis mismatches plan revision | `packet_stale` |
| `evidence_missing` | Required evidence type unavailable | `evidence_missing` |
| `branch_stale` | Base branch behind upstream | `branch_divergence` |
| `provider_failure` | Model API returned error / timeout | `provider_failure` |
| `environment_broken` | Workspace/tooling not ready for execution | `environment` |

## Recovery Recipes

### 1. stale_approval

```text
Steps:
  1. Diff the approved artifact vs current to identify material changes
  2. If changes are non-material → mark approval as current, record waiver
  3. If changes are material → request re-approval from authority source
  4. If authority source unavailable → escalate

Max attempts: 1
Escalation: alert_human
```

### 2. stale_review

```text
Steps:
  1. Diff reviewed_revision vs current_revision
  2. Any candidate edit invalidates old review; revalidate current scope and evidence, never bless stale PASS with a cleanup label
  3. Resume via engineering-workflow-router at the earliest unresolved gate in route-contracts.json; missing/stale independent review returns to its corresponding independent-review prerequisite, never directly dual-review. Earlier approval/design/plan/TDD gaps take precedence.
  4. After current independent coverage/cardinality passes, run dual-review then separate final-verification as required by route; FAIL blocks downstream and requires authorized implementation repair/re-review

Max attempts: 1
Escalation: block and repair current review; disclosure does not waive the gate
```

### 3. packet_stale

```text
Steps:
  1. Compare packet_basis_revision vs canonical plan revision
  2. If only metadata drifted → update packet fields, revalidate
  3. If scope changed → rebuild packet from current plan
  4. If plan itself is stale → escalate to planning repair

Max attempts: 1
Escalation: alert_human (plan repair may need design review)
```

### 4. evidence_missing

Applies to proof/evidence collection for the same acceptance criterion/evidence item across all routes, tools, agents, gates and session restarts. Count actual unsuccessful collection attempts, not report formatting or guidance; a successful valid collection resets only that item. Switching agents or renaming a cause does not reset the count. Candidate drift alone does not reopen an unchanged exhausted gap.

```text
Steps:
  1. Identify the criterion and correct evidence type (code / screenshot / runbook / rehearsal / operational).
  2. Retain the candidate binding, attempt history, commands/output refs, failure reasons and missing evidence in existing outcome/recovery records.
  3. Collect via the narrowest available method; count the initial unsuccessful collection as attempt 1 (not three retries after the initial attempt).
  4. On the third consecutive failure, stop automated evidence collection for this item. Mark 待人工验证 / HUMAN VERIFICATION REQUIRED and hand off concrete human verification steps and expected observations.
  5. Until human verification occurs, retain unknown/unsatisfied and NOT YET COMPLETE where the criterion is required: handoff is not PASS, COMPLETE or a waiver. Do not cycle through more agents, tools or gates to re-prove the same unavailable evidence.
  6. If a human verifies, record the actual human verifier, method, observed result and evidence refs; never invent a verifier, result or evidence. Apply existing gate evidence requirements; a manual claim cannot substitute for required machine provenance or independence.

Max attempts: 3 total collection attempts, including the initial attempt; stricter scenario budgets still apply.
Escalation: alert_human; stop immediately if unsafe, permission-denied or clearly impossible — do not force three attempts.
Resume: only after an actual relevant condition change or explicit human instruction; preserve prior failures, explain the renewed bounded attempt, and obtain valid evidence before resolving the gap.
```

中文：同一证据项连续三次无法取得有效证明，即停止自动取证并注明“待人工验证”；首次失败计入三次，换工具、代理或重启不清零。记录缺口、实际失败历史和人工检查方法，未验证不得标为通过。人工完成后记录真实验证人、方法、观察结果和证据；无法安全取得的证据可提前移交，不必硬试三次。

### 5. branch_stale

```text
Steps:
  1. Fetch upstream main
  2. Rebase or merge-forward current branch
  3. Re-run affected tests
  4. If conflicts → abort rebase, escalate

Max attempts: 1
Escalation: alert_human (manual conflict resolution needed)
```

### 6. provider_failure

```text
Steps:
  1. Wait for cooldown period (30s default)
  2. Retry with same model/provider
  3. If still failing → switch to fallback provider if configured
  4. If no fallback → escalate

Max attempts: 2 (one retry, one fallback)
Escalation: alert_human
```

### 7. environment_broken

```text
Steps:
  1. Re-run environment readiness check
  2. If tool missing → attempt install via known package manager
  3. If workspace corrupted → suggest clean checkout
  4. If still broken → escalate

Max attempts: 1
Escalation: alert_human
```

## Recovery Ledger

Current implementation writes numeric schema_version=2 JSONL with lane_id, actual candidate_fingerprint, evidence_refs, scenario, attempt/max_attempts, state, steps_taken, result, evidence and started_at. States: attempted/recovered/partial/failed/escalated/not_needed. No completed_at/steps_remaining/recipe_id auto-generation is promised.

```bash
python3.11 workflow-shared-references/scripts/recovery_ledger.py \
  --scenario stale_review --attempt 1 --max-attempts 1 \
  --state recovered --step <actual-executed-step> \
  --lane-id <actual-lane> --candidate-fingerprint <actual-hash> \
  --evidence-ref <state-relative-current-json> --ledger <absolute-ledger-jsonl>
```

Read refs from real execution, not examples. Consumer requires schema 2, matching current candidate/lane and latest state recovered/not_needed. Each state-relative ref explicitly binds lane_id, candidate_fingerprint, nonempty argv command, absolute candidate-root cwd, integer exit_code=0 and substantive inline output or state-relative output_ref with raw-byte SHA256. All refs are preflighted, then commands are actually replayed and output compared; candidate identity is checked before/after replay and persistent caches do not skip it. Local replay is neither identity authentication nor a sandbox. `not_needed` is an explicit evidence-backed no-recovery declaration for L4, not absence of recovery evidence. Preserve legacy history separately and create revalidated current lineage; no automatic legacy acceptance. 恢复声明或 exit 0 不等于已恢复；必须有当前绑定证据与真实重放。

Recovery does not relax route closeout: audit still compares its scoped source baseline at exit (detection, not OS write protection); exploratory still needs result/evidence and legal time evidence, with expired timebox `INCONCLUSIVE` + shortfall + next/stop, never `keep`. The four overlays (`doc-only`, `ops-change`, `perf-only`, `data-mutation`) remain restricted to their canonical `allowed_routes` (currently lean/full), inherit primary-route gates and do not automatically execute domain safeguards. Final Green consumes real inputs and replay, not a stored SATISFIED declaration; recursive gate replay is rejected. 恢复不降门禁、不把超时探索变成验收，也不以声明代替 Green 执行。

## Compression / Cache / Restart Recovery

Before any gate decision, restore exact approval/authority artifact and revision, supersession, whole-tree candidate, historical FAIL reviews, blockers, coverage/execution refs and next from canonical state plus hash-checked full history. The pack context_compactor archive is a local file utility, not Hermes native compression; neither summaries nor session checkpoints authenticate gate truth. Missing/tampered persistence blocks lossy compaction; deleted history cannot be invented.

Resume at the earliest unresolved gate, not task COMPLETE/current HEAD. Revalidate canonical whole-tree fingerprint, plan/packet/acceptance, workspace/environment, exact command/output/exit content and required gate coverage. TTL expiry, restart, candidate or binding drift invalidates freshness; persistent cache entries are advisory even with matching keys. Reread exact targets and actually replay authorized execution refs on every invocation, comparing output and candidate before/after. Only already-executed same-binding results within that invocation can be reused. Preserve old FAIL/superseded artifacts; new evidence is not proof old failure never occurred. Missing/stale independent review goes to independent-review, not dual-review by default.

## Recovery Policy Rules

1. **Bounded controller attempts** — use the scenario budget above (usually one; evidence collection at most three total; provider at most two), never unbounded loops. These are procedure limits, not an automatic scheduler. Exhaustion blocks/escalates; recording partial or an exit 0 does not establish recovered gate truth.
2. **Recovery must leave the lane in a recoverable state** — a failed recovery must not make the lane state worse. Always preserve the pre-recovery artifact snapshot.
3. **Recovery runs only when the fault class is recognized** — unknown fault classes escalate immediately without automatic recovery.
4. **Recovery for `lane.failed` is not automatic** — `lane.failed` means the lane is unrecoverable. Recovery recipes only apply to `lane.blocked` events with a recognized fault class.
5. **Ledger entries are evidence** — they are admissible in final-verification as recovery context. A lane that required recovery should disclose the recovery ledger in its verification evidence.

## Integration

- `shared-fault-taxonomy.md`: maps fault classes to failure scenarios
- `shared-lane-event-schema.md`: provides the `lane.blocked` event that triggers recovery
- `shared-status-templates.md`: `blocked_by` should use fault class labels from this taxonomy
- `final-verification`: recovery ledgers are evidence in the green contract evaluation