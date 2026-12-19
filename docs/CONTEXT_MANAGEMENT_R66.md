# 上下文管理对齐 Hermes（r66/r67）

## 目标
把 Fish Harness 的上下文管理从“精简可用”提升到与 Hermes 同一工程水平，并借鉴 Hermes 的工程化能力。

## Hermes 能力 → Fish Harness 实现对照

| Hermes 能力 | Fish Harness r66/r67 |
|---|---|
| provider usage 真实 token accounting、cached tokens | `context_accounting.py`：解析 prompt/completion/total/cached，provider 锚定 + 正增量；`<home>/context_usage/<session>.json` 持久化；字符估算仅回退 |
| 多来源 context window / pinned | 现有 catalog/override/effective cap 保留；policy/report 增 `usage/tokens_source/threshold` |
| typed summarizer input 防伪造 | `build_typed_summary_messages` 保留真实 role，tool_call/tool 配对修复，指令锚点保留在 messages[1] 兼容 |
| 摘要路由超时/fallback/refusal/overflow/cooldown/deterministic pin | `context_resilience.SummaryRouter`；每次尝试遥测进入 compaction event `summary_attempts` |
| 工具结果归档与恢复指针 | prune stub 带 `session_search(session_id='...', role_filter='tool', detail='full')`；`session_search` 直接读取原始 append-only 事件（压缩/裁剪后仍可恢复），支持 role_filter/detail |
| skill_view 保护与重载标记 | `prune_tool_outputs` 保留 skill_view 正文；摘要追加 `Skill Safety Rule` |
| post-tool prune-only / 先裁剪再摘要 | `tool_prune` 事件 overlay stub（不重写原始事件）；在工具结果后自动触发；触发后重置 usage anchor |
| idle compaction | `idle_compaction_seconds` > 0 时，下回合前按约半阈值压缩，事件 `auto_reason=idle` |
| pre-compress checkpoint fail-closed | `ContextCheckpointStore`（atomic、0600、sha256）；`context_checkpoint_required` 失败即 `compaction_failed` 不压缩 |
| per-session compression lock / stale 回收 | `CompressionLock` 文件锁；冲突 `compaction_skipped reason=locked`；stale-after 可回收 |
| context breakdown / context report | `context_report` 分类：system/skills/memory/project/git/repo_map/goal/tools/history；usage/threshold/remaining |
| @file/@folder/@diff/@url 引用展开 | r67：`@file/@folder/@image/@link` 行级展开；工作区边界、敏感路径拒绝、二进制跳过、预算截断、私网/loopback 链接拦截、不内联图片 base64 |
| 配置与文档 | config DEFAULTS + Config 页 schema 字段 + 本文件/DESIGN/REVIEW |

## 关键行为
- 自动压缩触发：优先 provider 返回的 prompt tokens + 新增消息增量；压缩/裁剪后重置锚点，下一次 provider 响应重新建立真实计数。
- 摘要调用不会阻塞 loop：每个路由在 daemon worker 中执行并按 `summary_timeout_seconds` 超时；连续超时进入冷却并启用确定性摘要，直到冷却结束。
- 压缩前默认写检查点；`context_checkpoint_required=true` 时写入失败直接 fail-closed，不丢历史。
- 同会话并发压缩由锁串行化；锁冲突产生可审计的 `compaction_skipped`。

## 已知不适用/未实现
- provider 原生 compaction（如 Codex native）：当前 Fish provider 为 OpenAI-compatible，无原生 compact API；已通过 staged engine 覆盖。
- 多模态图片淘汰：当前 provider 消息文本化，没有 image token/eviction 模型；@image 仅给路径元数据不内联 base64。
- Hermes 级 prompt-cache tier/handoff（5m→1h cache 升级等）：当前系统前缀稳定 + 统计 cached_tokens，不实现私有 cache tier API。
- @diff/@git/@url 插件自动补全：保持桌面附件实际使用的 file/folder/image/link 四种引用，避免引入额外命令执行面。

## 验证
- tests/test_r66_context_hermes_parity.py（17）、tests/test_r67_context_refs.py（4）。
- TDD T136：RED 21 failures/0 errors → GREEN；T137：RED 4 failures/0 errors → GREEN。
- 全量：595 tests OK（skipped 94）。
