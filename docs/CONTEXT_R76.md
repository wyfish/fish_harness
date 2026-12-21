# 上下文 SQLite 物化投影与增量计量缓存（r76）

原则不变：**append-only JSONL 仍是唯一真相**；`context_index.db` 与 meter cache 都是可随时删除、可从 JSONL/ledger/archive 重建的派生层。

## 1. 可重建 SQLite 物化投影（src/fish_harness/context_index.py）
- 数据库：`<home>/context_index.db`（stdlib `sqlite3`，WAL + busy_timeout=5000，进程内 RLock）。
- 表：
  - `meta`：schema version
  - `sessions`：session_id / path / size / mtime_ns / ledger_sig / events_count / updated_at
  - `context_events`：compaction/\*、tool_prune、micro_compaction、checkpoint/restore、image_offload、context_overflow_recovery、context_drift_report、session/end-seed 等事件的 seq/type/tokens/degraded/depth/rehydrated/compaction_id
  - `compactions`：压缩时间线（trigger/auto_reason/tokens_before/after/degraded/checkpoint_depth/rehydrated/summary_route/summary_chars/summary_text）
  - `ledger_facts`：事实账本（kind/key/text/pinned/confidence/provenance）
  - `artifacts`：工具输出归档与 archive_index 条目（seq/name/path/chars/created_at）
  - `artifacts_fts` / `facts_fts`：FTS5 全文索引（不可用时自动降级为 LIKE，转义 `%`/`_`）
- 同步：
  - `sync_session(session_id, log=None, ledger=None, force=False)`：按 `size:mtime_ns` + ledger 签名增量重投影；JSONL 未变则 no-op；删除真相文件会清理该会话投影；空/不可读日志不会覆盖已有投影。
  - `sync_all()` 扫描 `sessions/*.jsonl` 与 `context_ledgers/*.json`（补齐仅有 ledger 的会话）。
  - `rebuild()` 清空全部表并从 JSONL/ledger/archive_index 全量重建；删库后重建可完全恢复。
- 查询：
  - `timeline(session_id)`、`facts(session_id)`、`events(session_id, types=, limit=)`、`artifacts(session_id=None)`
  - `search(query, session_id=None, limit=20)` → artifacts + facts（FTS5 优先，LIKE 回退）
  - `metrics(session_id=None)`（sessions/events/compactions/degraded/tokens_saved/facts/pinned_facts/artifacts/rehydrated/fts）、`status()`
- 接入点：
  - Loop `_persist_ledger` 后 best-effort `_sync_context_index(thread, ledger)`（`context_index_enabled` 默认 true）
  - `FishRuntime.context_report(session_id)` 附加 `report["context_index"] = {metrics, timeline[-5:]}` 并同步
  - 桌面 API：`GET /api/v1/context/index?session=`（metrics + timeline + facts + artifacts）、`GET /api/v1/context/search?q=&session=`
  - CLI：`fish context --index-rebuild`、`--index-status`、`--search QUERY`

## 2. Meter 增量 fold 缓存检查点
- `context_meter.IncrementalMeter`：
  - 对每条消息计算确定性 hash + 基础 token（text/tool_calls/message overhead）与 image token，按前缀复用；
  - 历史追加时只 fold 新后缀；中间编辑/压缩后从变化点重算；缓存损坏/版本不匹配/默认图片 token 配置变化自动回退全量；
  - 缓存文件 `<home>/context_usage/<session_id>.meter.json`（0600，tmp+replace，可删除）；
  - 结果与 `ContextMeter.measure` 逐字段一致，`breakdown.meter_cache` 报告 reused/computed/hit。
- Loop：`context_meter_v2=True` 时 `_measure_meter` 使用 `IncrementalMeter`（`context_meter_cache` 默认 true）写缓存；`_measure_history_tokens(..., thread=)` 同步接入。

## 配置
新增 `context_index_enabled=true`、`context_meter_cache=true`；`conversations.py` 的 `sessions.db` 仍是会话列表/搜索索引，上下文投影是独立的可重建 `context_index.db`。

## 验证
- 新增 tests/test_r76_context_index.py（6 tests）：投影全字段、FTS/ LIKE 回退、删库重建、JSONL 变更/删除同步、桌面 API/报告接入、loop 压缩刷新索引、增量 meter 与全量一致、前缀复用/失效/损坏回退、loop meter cache 落盘。
- Python 全量 615 tests OK（0 skipped）；桌面端 18 vitest OK。
