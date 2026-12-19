# 上下文管理 v2 Phase 1 实现（r69）

## 交付范围
仅交付设计 v1.1 Phase 1：事务化事件、fail-closed、恢复阶梯、旧日志兼容、故障注入验证。

## 事件协议
- `compaction/start`: `{compaction_id, trigger, auto_reason, base_generation, base_seq, owner:{pid}, checkpoint, engine, policy, instructions}`。仅锁 + 基线；不改变模型投影/不递增 generation。
- `compaction`（唯一提交事件，兼容旧名）: 在旧字段（summary/tail/tokens_before/after/forgotten_seqs/pruned_tool_results/summary_attempts/checkpoint...）之上增加 `{compaction_id, trigger, base_generation, surface_generation, base_seq, start_seq, shadowed_seqs, shadowed_range, degraded, degraded_reason, finish_reason}`。`SessionLog.messages()` 仅在此事件上替换 surface；`surface_generation` +1。
- `compaction/end`: `{compaction_id, trigger, error?:{code,message}, stage?, committed_seq?}`；释放锁/记录结果；投影忽略。

## 失败码
- `changed`: 摘要期间 session events/generation 变化（CAS 失败），不提交。
- `summary_truncated`: 摘要达到 max_summary_chars 或 finish_reason=length/max_tokens，默认不提交。
- `deterministic_fallback`: 摘要模型失败进入确定性 digest，默认不提交；需 `context_degraded_fallback=true`。
- `summary_not_smaller`: framed summary tokens >= shadowed tokens，始终拒绝提交。
- `no_compactable_range`: 没有安全可压缩 older 区间，不写 start/replacement。
- `orphan_start`: 打开 session 时发现 dead/missing-owner 的未闭合 start，自动闭合。
- `busy`: active compaction start 存在（同进程/存活 owner），返回 compaction_skipped。
- `locked`: 文件级 compression lock 冲突（保留既有行为）。

## 恢复阶梯（Phase 1 最小版本）
- 自动/溢出压缩被 blocked：发出 `compaction_blocked`（reason/message/remediation），设置 turn 内 blocked latch，不重复尝试；下一 user turn 重置。
- Provider overflow 且压缩未提交：发出 `context_overflow_unrecoverable`，返回 turn_aborted/provider_error，不再无意义重试 provider。
- 显式 degraded 模式允许 truncated/deterministic 提交，并在 commit 标记 degraded=true 与 degraded_reason。

## 兼容性
- 旧 `compaction`/`tool_prune` 事件继续投影；旧 CLI/Desktop API 返回 engine/summary/tokens 字段保持。
- 修改的既有测试：r15（摘要 provider 失败测试显式 `context_degraded_fallback=true`）；r5 CLI/Desktop compact（home config 显式降级以测试旧 fallback 行为）；r5 overflow 测试补充可压缩历史（无 older 时按设计应返回 unrecoverable）。

## 验证
- `tests/test_r69_context_transaction.py` 12 tests：start-commit-end 顺序、generation/legacy 投影、changed 中止、orphan 恢复与 busy、截断/非缩小/deterministic fail-closed、changed 后无 commit、checkpoint 失败无 start、自动 blocked 锁存与下一 turn 重试、overflow unrecoverable、旧日志兼容。
- 全量：607 tests OK（skipped 94）。
