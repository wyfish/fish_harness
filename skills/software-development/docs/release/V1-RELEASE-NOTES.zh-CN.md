# Software-Development Workflow Pack V1 发布说明

## 状态

V1 已可投入使用。

这是 software-development workflow pack 第一个稳定的 controller-first 版本。经过静态结构审查、对抗式工作流测试、真实多回合任务模拟，以及 controller 行为演练之后，当前版本已达到 v1-ready。

## V1 交付内容

V1 为 Hermes 提供了一套纪律化的软件开发工作流技能包，并稳定具备以下能力：

- 一个默认执行控制器：`claw-inspired-operator`
- 在 `fast`、`exploratory`、`lean`、`full` 之间进行显式路由
- 在进行有意义的路由、评审、恢复或完成声明之前，先做 readiness-first 检查
- 为非平凡工作保留 design-before-code 保护
- 以小任务为单位推进，并保持显式 acceptance 与任务状态
- 对 `fast`、`lean`、`full` 的完成声明，强制要求明确 review 与 final verification
- 对 exploratory 工作使用探索性收口，而不是假装已经完成 implementation
- 保持 controller-visible 的 resume state，避免依赖 transcript archaeology
- 使用共享紧凑状态块，维持 low-token 输出纪律
- 显式处理 stale authority、stale review、stale packet basis、supersession、remap 与 evidence conflict
- 基于证据给出完成判断，并支持 non-code evidence gating

## 稳定运行模型

V1 的公开运行模型如下：

- 1 个默认入口：
  - `claw-inspired-operator`
- 2 个 router：
  - `engineering-fast-slow-router`
  - `engineering-workflow-router`
- 3 个执行 lane 加 1 个 exploratory lane：
  - `fast-path-execution`
  - `exploratory-spike-execution`
  - `lean-disciplined-execution`
  - 完整 gated 路径：`design-spec` -> `task-planning` -> implementation
- 2 个 pack-level gate：
  - `dual-review`
  - `final-verification`

## 验证总结

V1 readiness 建立在三层验证和最终边界修复之上：

1. 静态与结构审查
- 检查 route/gate 边界
- 检查共享 canon 与状态模板的一致性
- 检查 low-token 输出模型的一致性

2. 对抗式场景测试
- 在用户施压下验证 route truth
- 在 stale packet、stale review、superseded authority 情况下验证 gate preservation
- 在 resume conflict 与 conflicting evidence 情况下验证 low-token recoverability

3. 真实任务模拟与 agent 行为演练
- 模拟多回合工程任务，包括需求变化与执行压力
- 逐回合模拟 controller 的最小合法输出
- 验证最小输出在低 Token 下仍能保留 route、gate、lineage 与 verification truth

在 V1 前完成的最终边界修复：
- 明确 exploratory reroute-ready hold 语义，避免在 exploratory 主问题已回答后仍被错误地表述为未解决
- 为紧凑 resume-conflict 输出显式补入 `approval_state`，从而在低 Token 的恢复场景下保留 stale approval truth

## V1 的关键保证

V1 设计上要在正常使用中稳定保持以下保证：

- 新任务在执行前先经过 workflow-intensity classification
- 恢复任务会路由到最早的 unresolved lawful gate
- 小步或直接执行路径不会抹掉 review 或 verification 义务
- 评审后的改动不会继承过期的 PASS verdict，除非 freshness 已被修复
- 当 acceptance 到 evidence 的映射不完整或不明确时，completion 会被阻止
- 缺失 non-code evidence 与缺失 code evidence 一样，都可以阻止 completion
- 优先使用紧凑输出，但紧凑性不能凌驾于 route truth、gate truth、lineage truth 或 resume truth 之上

## V1 的重要边界

V1 已稳定，但它是有意保持保守的。

这套 pack 的目标是纪律化工程执行，而不是为了速度绕过工作流 gate。fast 仍然是严格限界的。lean 仍然保留 review 与 verification 意识。full 仍然保留 design 与 planning gate。exploratory 工作则以 exploratory truth 收口，而不是冒充 implementation 完成。

## 建议冻结范围

如果进行 V1 freeze，建议优先冻结以下内容：

### 核心 controller 与 route/gate 技能
- `claw-inspired-operator/SKILL.md`
- `engineering-fast-slow-router/SKILL.md`
- `engineering-workflow-router/SKILL.md`
- `fast-path-execution/SKILL.md`
- `exploratory-spike-execution/SKILL.md`
- `lean-disciplined-execution/SKILL.md`
- `design-spec/SKILL.md`
- `task-planning/SKILL.md`
- `dual-review/SKILL.md`
- `final-verification/SKILL.md`

### 共享 canon 与状态参考
- `workflow-shared-references/references/pack-field-canon.md`
- `workflow-shared-references/references/shared-status-templates.md`
- `workflow-shared-references/references/shared-outcome-schema.md`
- `workflow-shared-references/references/shared-dispatch-readiness.md`
- `workflow-shared-references/references/shared-fault-taxonomy.md`
- `workflow-shared-references/references/shared-workflow-guardrails.md`

## 已知非阻塞后续项

以下内容可以作为 v1.x 的可选增强项，但不构成 V1 阻塞：

- 让 mid-task acceptance override 的 canon 表达更直白
- 让 full-route 中 user scope override 对 prior approved design scope 的覆盖关系更直白
- 持续 dogfood，观察 field-name drift 或 resume 输出过度压缩的问题

## 发布后的建议

V1 freeze 之后，建议进入一个简短的 dogfooding 观察期，而不是继续做结构性重设计。

重点观察：
- stale authority 是否被漏报
- review freshness 是否被压缩得过度模糊
- completion 是否在 evidence 尚未完整映射前被过早宣布
- low-token 输出是否丢失 resume-critical truth

如果出现问题，优先修补最小 canon 或模板，而不是重新打开整个 workflow model。

## 简短总结

V1 已 ready。

当前这套 pack 已经能够作为 Hermes 上一套纪律化、低 Token、controller-first 的软件开发工作流运行：
- 先路由
- 诚实守 gate
- 明确做 review
- 完成前做 verification
- 保留 resume truth
- 保持紧凑而不含糊
