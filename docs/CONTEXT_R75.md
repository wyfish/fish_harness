# 上下文管理补强（r75）

按评审建议补齐五类能力，全部有 deterministic 回归测试（tests/test_r75_recommendations.py, 14 tests）。

## 1. Hermes 式 recall 评测
- `scripts/context_eval.py` 新增 `run_recall_eval()` 与 `--recall`：
  - 固定 10 个事实问题（约束、验收、决策、待办、delegation id、commit、配置键、字段名、issue、错误类型）。
  - 三种策略：closed-book（无 ledger/无 anchor）、ledger+anchors、closed-book + 原始日志回查（session_search 模拟）。
  - 结果（rounds=4）：closed_book_recall=0.0，ledger_anchor_recall=1.0，recovery_recall=1.0；`run_eval_suite` 将 recall 纳入 passed 门禁。

## 2. DSH 式日志语义与取消
- `session/end-seed`：`Thread.stop()` 结束时写入；`active_compaction_start()` 只认最新 end-seed 之后的 start，旧生命周期遗留 start 不再阻塞。
- `compaction` 事件新增 `surface_op`（op=replace, start/end, generation, mode=compact|rehydrate）与 `checkpoint_depth`、`parent_summary_sha256`。
- 摘要取消：`do_compact(..., cancel_event=)` / `thread._compaction_cancel_event` → `SummaryRouter`、`call_with_timeout`、providers（Mock/Echo/OpenAICompat/FallbackProvider）均支持 `cancel_event`；取消产生 `compaction_blocked(reason=cancelled)` 并关闭事务。
- 压缩锁等待沿用 `compression_lock_wait_seconds`（排队语义）。

## 3. 摘要锚点索引、事实账本扩展、re-ground、depth rehydrate
- 事实类型扩展：`user_constraint`/`acceptance`/`decision`/`open_task` + 路径/命令/错误。
- `extract_anchors`：delegation/task id、commit sha、ENV/配置键、反引号 snake_case 字段、issue 号、*Error 类型；`ensure_anchors` 在剩余预算内自动回填 "Anchors (auto-indexed)"，且能从旧摘要锚点块继承，不跨多次压缩丢失。
- `ensure_pinned` 现按 pinned 优先回填所有 ledger 事实（遵守 max_summary_chars 硬预算）。
- `ContextFactLedger.reground(events)`：全文 provenance 复核并剔除无法接地的事实；loop 每 `ledger_reground_every`（默认 4）次压缩发出 `context_drift_report` 事件。
- 摘要深度：`checkpoint_depth` 超过 `max_summary_depth`（默认 6）时从 `SessionLog.raw_messages()` 原始事件重建 older 区域并重新摘要（`surface_op.mode=rehydrate`）。

## 4. provider 原生压缩 / micro-compaction / handoff / usage 分桶
- `OpenAICompatProvider(native_compaction=True, native_compaction_threshold=N)` 在请求体加入 `context_management=[{type: compaction, compact_threshold: N}]`；loop `_route_budget` 在 native 可用时给本地阈值留 `native_compaction_margin`（默认 8192）安全边界。`native_compaction` / `native_compaction_threshold` 从 config 读取。
- `micro_compaction_enabled`（默认 false）+ `micro_compaction_threshold`（默认 0.55）：仅裁剪旧工具结果（tool_prune 事件，原始日志可恢复），不发摘要模型调用；发出 `micro_compaction` 事件。
- `handoff_on_model_switch`（默认 false）：模型切换压缩时追加 handoff 指令（保留目标/决策/开放任务/锚点/下一步）。
- usage 分桶：`extract_usage` 输出 disjoint 的 `uncached_input_tokens`、`cache_read_tokens`、`cache_write_tokens`、`output_tokens`、`reasoning_tokens`、`buckets_total_tokens`；`ContextUsageTracker` 快照/恢复与 reset 同步这些字段。

## 5. 工程硬化
- Windows 文件锁回退：`session._cross_process_lock` 使用 msvcrt.locking（POSIX 仍用 flock）。
- ContextMeter 校准：`meter_calibrations={model: factor}`（或 `meter_calibration_factor`），因子夹取 [0.75, 1.33]，无 provider usage 时生效并标记 `source=calibrated`，breakdown 带 calibration。
- 新增测试覆盖以上所有项；全量 Python 609 tests OK（0 skipped）。

## 新增配置（DEFAULT_CONFIG）
`max_summary_depth=6`、`ledger_reground_every=4`、`micro_compaction_enabled=false`、`micro_compaction_threshold=0.55`、`handoff_on_model_switch=false`、`native_compaction_margin=8192`；provider 侧 `native_compaction` / `native_compaction_threshold`；meter 侧 `meter_calibrations`。
