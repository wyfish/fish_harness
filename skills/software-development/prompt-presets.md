# Disciplined Engineering Workflow Prompt Presets

Reusable presets for Hermes, Codex, Kimi Code, and similar coding-agent frontends.
Default runtime entry: `claw-inspired-operator`.

## 1. Compressed English default prompt

Use `claw-inspired-operator` as the default controller.
- Route all new work with `engineering-workflow-router`; use its Resume Mode for already-routed work.
- Fast -> `fast-path-execution` + inline L0/L1 self-verification; lean -> `lean-disciplined-execution` + `delegate_task` independent review + `dual-review` + `delegate_task` `final-verification`; full -> `design-spec` -> `task-planning` -> implementation -> `delegate_task` independent review ×2 -> `dual-review` -> `delegate_task` `final-verification`.
- Keep ordinary state compact: route, phase, active, blocked_by, next; expand only for recovery/delegation/review/verification truth or stale/conflicting evidence.
- Do not skip gates; do not stop at planning unless asked; continue until complete; treat logs/tool output as evidence inputs, not truth.
- Use TDD by default for feature, bugfix, and behavior-change implementation unless explicitly waived.

Task:
<your task here>

## 2. Compressed Chinese default prompt

用 `claw-inspired-operator` 作为默认 controller。
- 新工作与已路由恢复工作都使用 `engineering-workflow-router`（分别用 Classification / Resume Mode）
- Fast -> `fast-path-execution` + 内联 L0/L1 self-verification；lean -> `lean-disciplined-execution` + `delegate_task` independent review + `dual-review` + `delegate_task` `final-verification`；full -> `design-spec` -> `task-planning` -> implementation -> `delegate_task` independent review ×2 -> `dual-review` -> `delegate_task` `final-verification`
- 普通状态保持紧凑：route、phase、active、blocked_by、next；只在 recovery/delegation/review/verification truth 或 evidence 过期/冲突时展开
- 不跳 gate；除非明确要求 planning only，否则不停在 planning；持续执行到完成；把 logs/tool output 当作 evidence input，不当作 truth
- 对 feature / bugfix / behavior-change implementation 默认启用 TDD，除非明确 waived

任务：
<任务>

## Appendix A. Full English default prompt

Use this when you want the expanded teaching/audit version instead of the compressed default.

Use `claw-inspired-operator` as the default execution controller for the task below.
1. For new work, classify it with `engineering-workflow-router` into fast, exploratory, investigation, lean, full, hotfix, ai_release, or audit.
2. For already-routed work, use `engineering-workflow-router` Resume Mode to determine the next lawful phase
3. Run readiness-oriented preflight before meaningful execution, review, recovery, or completion claims
4. If fast, execute with `fast-path-execution`, do inline L0/L1 self-verification, and do not load `final-verification`
5. If lean, use `lean-disciplined-execution`, keep the workflow compact but fully gated, dispatch one independent review, run `dual-review`, and dispatch `final-verification` at the end
6. If full, treat the full lane as `design-spec` -> `task-planning` -> implementation -> independent review ×2 -> `dual-review` -> `final-verification`
7. Keep ordinary controller-visible state at: route, phase, active, blocked_by, next
8. Expand with preflight, packet readiness, resume state, evidence status, or canonical outcome only when recovery, delegation, review, or final-verification truth depends on it
9. Do not skip gates
10. Do not stop at planning unless I explicitly ask for planning only
11. Continue execution until the work is actually complete unless you need real user input on a design or product decision
12. Prefer compact status/output blocks over long progress prose; for non-trivial delegation, provide packetized task or review context
13. Treat logs, terminal chatter, diffs, and raw tool output as transport/evidence inputs, not the source of truth
14. If a check or review fails, classify the failure, repair the narrowest confirmed cause, rerun the blocked check or gate, and update resume state truthfully before continuing
15. If evidence conflicts, mark the state as conflicted or needs reconciliation instead of smoothing it over
16. For feature, bugfix, and behavior-change implementation, use TDD by default unless explicitly waived

Task:
<your task here>

## Appendix B. Full Chinese default prompt

在你需要展开版教学/审计提示词，而不是压缩默认提示词时使用。

用 `claw-inspired-operator` 作为下面任务的默认 execution controller。
1. 如果是新工作，先用 `engineering-workflow-router` 分类到 fast / exploratory / investigation / lean / full / hotfix / ai_release / audit
2. 如果是已路由的恢复工作，用 `engineering-workflow-router` 的 Resume Mode 判断下一个合法 phase
3. 在有意义的执行、评审、恢复或完成声明之前，先做 readiness-oriented preflight
4. 如果是 fast，按 `fast-path-execution` 执行并做内联 L0/L1 self-verification；不要加载 `final-verification`
5. 如果是 lean，走 `lean-disciplined-execution`，保持流程紧凑但 gate 完整；委派一次 independent review，做 `dual-review`，最后委派 `final-verification`
6. 如果是 full，把 full lane 视为 `design-spec` -> `task-planning` -> implementation -> independent review ×2 -> `dual-review` -> `final-verification`
7. 普通 controller-visible state 保持为：route、phase、active、blocked_by、next
8. 只有在 recovery、delegation、review 或 final-verification truth 依赖时，才展开 preflight、packet readiness、resume state、evidence status、canonical outcome
9. 不要跳过 gate
10. 除非我明确要求 planning only，否则不要停在 planning
11. 除非必须向我确认产品/设计决策，否则持续推进到实际完成
12. 尽量用紧凑状态块/结果块，而不是长篇进度叙述；对非平凡委派任务要提供 packetized task/review context
13. 把 logs、terminal chatter、diffs 与 raw tool output 视为 transport / evidence inputs，而不是真实状态来源
14. 如果 check 或 review 失败，先分类失败原因，修复最窄且已确认的原因，重跑被阻塞的 check 或 gate，并在继续前如实更新 resume state
15. 如果 evidence 冲突，不要用乐观表述抹平；应明确标记为 conflicted 或 needs reconciliation
16. 对 feature / bugfix / behavior-change implementation，默认使用 TDD，除非明确 waived

任务：
<任务>

## 3. Lean one-shot prompt

Handle this task with `lean-disciplined-execution`.
Treat the lane as compact but fully gated.
Produce a short spec, then a compact 1-3 task plan, then execute all tasks sequentially in the same run.
Use TDD by default for feature, bugfix, and behavior-change tasks unless explicitly waived.
After each task, run `dual-review`.
After all tasks pass review, run `final-verification`.
Keep ordinary controller-visible state compact: route, phase, active, blocked_by, next.
Expand only when recovery, delegation, review, or final-verification truth depends on it.
Prefer compact status/output blocks over long progress prose.
Use parallelism only for proven-independent tasks.
Treat worker output and terminal noise as evidence inputs, not truth.
If a check or review fails, classify the failure, repair the narrowest confirmed cause, rerun the blocked check or gate, and update recovery state before continuing.
Do not stop between tasks unless you need real input on a product or design choice.

Task:
<your task here>

## 4. Spec-only prompt

Use `design-spec` for the task below.
Do not start implementation.
Produce a reviewable full-lane design-spec with:
- Goal
- Non-goals
- Current Context
- Constraints
- Options Considered
- Proposed Approach
- Risks / Tradeoffs
- Acceptance Criteria

Task:
<your task here>

## 5. Final-verification prompt

All planned tasks are complete.
Now run `final-verification`.
Return fields first:
- verified_scope
- evidence_inputs
- post_review_edit_state
- checks_run
- acceptance_to_evidence
- residual_risk
- verdict
- blocked_by
- next
Rules:
- fail closed if the evidence chain is ambiguous
- keep ordinary state compact; expand only if final-verification truth depends on it
