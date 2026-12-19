# 上下文管理 v2 加固实现（r71）

## 覆盖项
1. ContextMeter 接入 loop：`context_meter_v2=true` 时 `_estimate_prompt_tokens` 使用统一 meter（CJK/ASCII/图片分项）。
2. Route policy 接入自动压缩：`_maybe_auto_compact` 使用 per-route threshold/headroom/output_reserve；staged tail budget 使用 route retain_tokens。model catalog（`use_model_catalog`）可解析已知模型窗口。
3. FactLedger loop 集成：压缩前 ingest+provenance 校验（`prune_unverified`），staged_compact 回填 pinned；ledger 持久化 `context_ledgers/<session>.json`（0600），事件记录 ledger_facts/pinned/verified；summary_version/parent_id 版本链。
4. 摘要路由：无显式 compaction_provider 时使用 `_answered_route_provider`（`summary_use_answered_route`），fallback main 保留；`summary_route_source` 标注真实来源。
5. Summary capability/cache：`SummaryRouter.complete(..., tools, send_tools)` 仅对 `supports_tools=true` 的 provider 发送 tools，`cache_alignment` 需要 `supports_tool_choice_none=true` 才为真；事件记录 cache_alignment/tools_sent。
6. 摘要安全/质量：secret 扫描脱敏（sk-/api_key/token/private key）；`summary_schema_required + summary_required_sections` 校验标题/结构，失败 fail-closed summary_invalid_schema；tool_call marker 在严格模式判失败；事件记录 summary_sanitized/schema_ok。
7. Thrash 冷却：`compaction_thrash_cooldown_seconds` 写入 thread + `context_cooldowns/<session>.json`（0600），冷却期内自动压缩跳过。
8. cache-aware pruning：`cache_stable_prefix` 保护前缀消息不被裁剪（staged 与 post-tool prune 均生效），减少破坏 provider KV cache 前缀。
9. 归档/索引/保留：pruned artifacts 写 `artifacts/archive_index.jsonl`（session/seq/name/path/chars）；`artifact_retention_seconds` / `artifact_max_total_bytes` 自动清理；`session_search(archived=true)` 搜索归档索引与内容。
10. 检查点治理：`ContextCheckpointStore.save(redact=True)` 脱敏后写入（checksum 覆脱敏后 messages）；`prune(keep, max_age_seconds, max_total_bytes)`；loop 配置 context_checkpoint_redact/max_age/max_bytes。
11. 锁加固：CompressionLock 记录 pid/boot_id/host，boot_id 变化自动视为 stale（防 pid 复用）；支持 `compression_lock_wait_seconds` 等待；compaction/start owner 使用 owner_record。
12. 独立 section 预算：`context_sections.apply_section_budgets` 按 identity/project/memory/skills_index/repo_map/git_status 预算裁剪，按 SHED_ORDER 先丢弃 repo_map/git_status/skills_index 再动历史。
13. 图片 token 计量：ContextMeter breakdown.images（默认 765 tokens/图，可配置 image_tokens_default）；offload 投影接口继续可用。
14. 观测指标：`context_metrics.compute_context_metrics` 输出 compactions/blocked_reasons/tokens_saved/avg_reduction/degraded/thrashed/orphan_recoveries/block_rate；context_report 新增 metrics。
15. CLI 恢复：`fish context --session <id> --restore-checkpoint <path> --restore-mode branch|inline`；`fish context --list-checkpoints [--session <id>]`。
16. 归档一致性：session_search 新增 archived 参数，查询 archive_index + 文件内容，返回 sha256 短指纹。

## 仍未完全覆盖（诚实说明）
- 桌面端 UI 尚未增加 compaction timeline / restore 按钮；后端报告数据已具备（context_report.metrics/timeline/health/fact_ledger）。
- 图片 offload 仍为纯投影接口，尚未按具体多模态 provider 的图像 token 预算自动触发（已接入图片 token 计量）。
- shadow replay / A-B 与真实 provider 长程基准未接入自动门禁；context_eval 仍为 deterministic 合成评测。
- 摘要结构化校验基于已知标题/必需章节，不是完整 JSON Schema；冲突事实尚无用户交互式裁决 UI。
