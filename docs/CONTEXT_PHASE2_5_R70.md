# 上下文管理 v2 Phase 2-5 核心实现（r70）

## Phase 2：ContextMeter + Route Policy + 模型切换
- `context_meter.py`：统一测量（CJK 1.8 字符/token，ASCII 4 字符/token），envelope 指纹，provider usage 仅同 envelope 复用；输出 current/surface/threshold/remaining/ratio/source/breakdown。
- `context.py`：`resolve_route_policy(config, provider, model)` 解析 per-route context_window/output_reserve/headroom/threshold_ratio/retain_ratio/summary route；`resolve_threshold_tokens` 实现 `floor(min(W×ratio, W−O−B))`。
- `loop.py`：`model_switch_compaction` 在目标路由变化时按目标容量在 user message 前触发 compaction（trigger=model_switch），并记录 `summary_route_source`（explicit/answered_route/main）。

## Phase 3：cache-aligned 摘要、head/tail pruner、archive、图片接口
- `build_cache_aligned_summary_messages`：回放会话 system prompt + typed 历史 + 最终 CONTEXT CHECKPOINT COMPACTION 指令；`cache_aligned_summary=true` 启用。
- `prune_tool_outputs_with_meta`：支持 `head_chars`/`tail_chars`，尾部保留时插入 `middle pruned` 标记；默认保持旧行为（head 160/tail 0）。
- 压缩与 post-tool prune 在提供 home 时把原始工具输出归档到 `<home>/artifacts/<session>/pruned/<seq>-<name>.txt`（0600），stub 带 archive 路径与 session_search 恢复指针；事件记录 archived_tool_outputs。
- `context_images.py`：纯函数 `build_image_offload_targets` / `apply_image_offload`，把选中 image block 替换为只读路径占位文本，不修改输入；为多模态 provider 预留接口。

## Phase 4：FactLedger/DriftGuard、restore/branch、可观测性
- `context_ledger.py`：确定性抽取 user_constraint/file_path/command/error_fix，带 provenance；pinned（用户约束/验收）不可静默丢失；`verify_summary`/`ensure_pinned` 回填 `Verified facts (pinned ledger)`；同 key 不同 text 保留双方并标记 conflict_with；max_facts/max_chars 预算；`drift_report`。
- `staged_compact(..., ledger=...)`：摘要后校验 pinned 并回填 Verified facts，outcome 记录 `ledger_verified`。
- `context_checkpoint.restore_checkpoint(...)`：verify checksum/session，支持 `branch`（新 child session，parent_id 原会话）和 `inline`（append checkpoint/restore 事件，投影重置，不改写原始事件）；`SessionLog.messages` 支持 checkpoint/restore 投影。
- `context_report(..., events=...)`：新增 `compaction_timeline`（trigger/tokens/degraded/error）与 `health`（orphan_start_count/degraded_count/compaction_count）；runtime report 传入 log events 并附带 `fact_ledger`/`drift_report`。

## Phase 5：长程评测
- `scripts/context_eval.py`：deterministic 长程评测，10 轮重复压缩 + seeded pinned 约束，验证 pinned_fact_retention=1.0、drift_events=0、compactions>=rounds/2。
- r69 故障注入测试继续覆盖事务/orphan/CAS。

## 验证
- 新增 tests/test_r70_context_phases.py（11 tests）。
- 全量 618 tests OK（skipped 94）。
- 说明：cache_aligned_summary/model_switch_compaction/route_policies 默认关闭/为空以保持向后兼容；多模态 offload 为投影接口，尚未接入 OpenAI-compatible 文本 provider；CLI restore/UI 时间线为下一迭代展示层工作。
