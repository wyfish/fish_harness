# Fish Harness 上下文管理增强方案 v2（设计稿）

- 状态：PROPOSED（待用户批准；未进入实现）
- 适用对象：`/Users/yuwang/fish_harness`
- 基线：r67（已实现 staged 压缩、provider usage 记账、typed summary、SummaryRouter、checkpoint、compression lock、tool_prune、idle compaction、@ 引用展开）
- 对标：Hermes context compressor、DeepSeek Harness compaction/token-meter、Claude Code compaction/microcompact/memory
- 目标：在稳定性、健壮性、可恢复性、长期运行不漂移四方面达到生产级上下文治理水平，同时保持 Fish 的零第三方依赖、单机/桌面优先、可审计与可验证

## 1. 目标与边界

### 1.1 目标

1. 单一事实源：会话事件日志（append-only）是所有模型可见上下文、压缩、裁剪、恢复、计量的唯一权威。
2. 统一计量：所有触发、裁剪、摘要、UI 占用、报告共享同一 ContextMeter 结果；优先 provider usage，缺失时使用可解释、可校准的确定性估算。
3. 事务化变更：任何会替换/遮蔽历史或工具输出的操作都具备持久事务标记、范围稳定性校验、幂等 ID、提交/取消语义与崩溃恢复。
4. 失败保真：破坏性压缩在摘要劣化、截断、范围变化、检查点失败时默认 fail-closed，不用低质量摘要替换历史；降级模式必须显式、可审计。
5. 长期不漂移：多级摘要保留 checkpoint lineage、稳定事实账本、来源/时间/置信度，定期从原始日志/磁盘重新接地，防止 summary-of-summary 信息衰减与事实过期。
6. 缓存友好：摘要请求复用会话 system prompt、tools 与历史前缀，尽量命中 provider KV cache；记录 cache read/write。
7. 全链路可恢复：压缩前检查点、原始事件归档、工具结果恢复指针、模型切换/溢出/空闲/手动多入口一致、崩溃后可诊断、可回滚/分支恢复。
8. 可观测性：CLI/API/桌面端展示占用率、分类 breakdown、压缩事务时间线、触发原因、摘要预览、尝试遥测、checkpoint 链接。
9. 工程可验证：以 deterministic 测试、故障注入、长程漂移评测为门禁，不以主观“看起来更聪明”替代证据。

### 1.2 非目标

- 不自建 tokenizer 依赖（保持 stdlib only）；允许未来通过可选插件接入精确 tokenizer，但核心保持确定性估算 + provider usage 校准。
- 不复制 Hermes/DSH 的插件内核；Fish 采用单包内的清晰模块边界（Meter / Surface / Transaction / Policy / Summary / Archive / Report），避免引入 Cordis 级运行时复杂度。
- 本阶段不实现 provider 私有原生 compact API（OpenAI-compatible 无统一契约）；保留 adapter hook，未来可接。
- 不做跨设备同步/分布式锁；单机多进程仅用本地文件锁 + 事件日志 CAS。
- 不自动删除历史原始日志；归档清理只清理可重建缓存/检查点副本，原始事件保留。

## 2. 当前实现基线（r67）审计

### 2.1 已有能力

- `context.py`：`ContextPolicy`、`split_tail`、`prune_tool_outputs_with_meta`、`build_summary_messages`、`build_typed_summary_messages`、`summarize_older_detailed`、`staged_compact`、`context_report`
- `context_accounting.py`：`ContextUsageTracker` / `ContextUsageStore`（OpenAI/Anthropic usage 归一化，provider anchor + 估算增量，按会话持久化）
- `context_resilience.py`：`SummaryRouter`（超时、备用路由、refusal/overflow/auth/quota 分类、overflow 缩量重试、timeout cooldown、deterministic pin）
- `context_checkpoint.py`：`ContextCheckpointStore`（atomic/0600/checksum/保留份数）、`CompressionLock`（文件锁 + stale 回收）
- `context_refs.py`：`@file/@folder/@image/@link` 有界展开，安全边界与私网拦截
- `loop.py`：turn-start auto compact、overflow recovery、post-tool prune、idle compaction、provider usage 记录、compaction 事件遥测
- `session.py`：append-only 事件投影 + `tool_prune` overlay
- `agent.py`：`session_search` 原始事件读取（`role_filter`/`detail`）、runtime context report

### 2.2 关键缺口（按风险排序）

| 风险 | 当前行为 | 对标差距 |
|---|---|---|
| R1 摘要失败仍可能落地 | 摘要超长只 `[summary truncated]` 后继续；确定性 digest 失败也照常替换；`thrashed` 只阻止后续自动压缩，已发生的替换仍生效 | DSH 要求 framed summary 小于原范围，截断/失败不替换；Claude/Hermes 也倾向保守 |
| R2 事务不是日志内事务 | 文件锁 + checkpoint + 独立 compaction event；崩溃后锁靠 TTL，无 orphan start/end 检测、无范围 CAS | DSH 用 compaction/start-summary-end 日志锁与 surfaceOp 替换 |
| R3 计量不统一 | provider anchor + 字符 delta；未校验 request envelope 一致性；模型切换、工具 schema 变更、image/file 计价不参与；char/4 对 CJK/JSON 偏差大 | DSH tokenMeter replay-aware、per-node、route-priced、envelope-fingerprinted |
| R4 摘要不复用缓存前缀 | 摘要新建独立 system prompt，无法复用会话 system/tools 热前缀；cache read/write 只统计不利用 | DSH 摘要回放 system+tools+selected messages，最后追加指令 |
| R5 模型切换无自动压缩 | 切模型只改当前请求，不按目标窗口预先压缩；无 per-route policy | DSH 模型切换触发 compaction，answered-route 摘要 |
| R6 缺少图片/多模态 offload | 文本 provider；@image 仅路径元数据 | DSH image/offload 持久占位、route pricing、重试与回放 |
| R7 工具裁剪内容保真较弱 | 旧结果只保留 160 字符 head stub；无 tail/富结构/影子价格 | DSH head+tail 保留、rich block 保序、shadow price、可跳过摘要 |
| R8 长期漂移缺少治理 | 仅把旧摘要 merge；无 checkpoint lineage/事实 ID/来源/过期/再接地；summary-of-summary 多次后可能丢约束、旧事实固化 | Hermes 有 memory/summary 但同样弱于本方案目标；需主动设计 |
| R9 可恢复操作不完整 | checkpoint 可写但没有 CLI/API 恢复/分支流程；工具恢复只支持 session_search 全文检索，无统一 artifact handle | Claude Code rewind/checkpoint 体验；DSH 日志回放 + 源事件引用 |
| R10 观测面不足 | context report 为 JSON，桌面仅 Settings 原始展示；无占用率/压缩时间线/摘要预览/失败原因 UI | DSH 占用百分比、压缩统计行、预览面板；Hermes 上下文面板 |
| R11 策略配置粗粒度 | 全局阈值/保留；无 per-provider/model policy、无 headroom/output reserve 公式 | DSH threshold = min(W×ratio, W-O-headroom)，per-model 覆盖 |
| R12 并发/取消语义弱 | 每会话文件锁，冲突即跳过；无压缩排队、取消 token、范围变化错误分类 | DSH 在日志内锁 + 队列 + ManualCompactionErrorCode |

## 3. 设计原则

1. **Log is truth, surface is projection**：原始事件永不重写；模型可见 surface 由事件投影 + surfaceOp 计算；所有替换有 sourceEventSeqs/shadowedSeqs。
2. **One meter for every decision**：压缩阈值、裁剪判定、保留预算、报告、UI 全部调用 `ContextMeter.measure(session, request_envelope)`。
3. **Measure-then-act**：先测量、再决定；每次变更后重新测量；收益不足/范围无效/摘要截断 -> 不提交。
4. **Transaction first**：变更必须通过 `CompactionTransaction`；先持久 start 标记，再摘要，再 CAS 校验替换，最后 end；中途崩溃可检测。
5. **Fail-closed by default, degrade explicitly**：默认拒绝破坏性压缩；只有显式 `degraded_fallback` 配置才允许 deterministic digest，并且事件标记 degraded=true、摘要带内部警示、UI 显示降级。
6. **Cache-aligned summarization**：摘要请求回放原 system/tools/selected messages 前缀；只有最终指令与输出未缓存。
7. **Drift is a first-class metric**：长期事实不是“摘要文本里但愿还在”，而是带 ID/来源/有效期的 ContextFactLedger；每 N 次压缩或时间窗口从原始日志/磁盘重新验证。
8. **Bounded everything**：摘要输入/输出、checkpoint、archive、attempts、timeouts、retries、drift ledger 都有硬上限；无无界重试/递归。
9. **Reversible by construction**：检查点、原始事件、工具归档、分支 restore 使失败可回退；恢复不破坏原始日志。
10. **Observable and testable**：每个决策有 reason/trigger/metrics；每个核心不变量有 deterministic 测试 + fault injection。

## 4. 目标架构

```
                 ┌──────────────────────────────────────────────┐
                 │                SessionLog (truth)            │
                 │ raw events + surfaceOp + compaction tx +     │
                 │ image/offload + tool archive refs            │
                 └───────────────┬──────────────────────────────┘
                                 │ replay/project
                 ┌───────────────▼──────────────────────────────┐
                 │            SurfaceProjector                   │
                 │  event -> surface nodes (surface_generation)  │
                 │  shadowed ranges, tool pairing integrity      │
                 └───────┬───────────────────────┬──────────────┘
                         │                       │
        ┌────────────────▼──────┐    ┌───────────▼──────────────┐
        │     ContextMeter      │    │  Artifact/Archive Store   │
        │  envelope fingerprint │    │  raw tool outputs,        │
        │  provider usage anchor│    │  checkpoints, images refs │
        │  deterministic price  │    └───────────┬──────────────┘
        │  pressure/breakdown   │                │
        └───────────┬───────────┘                │
                    │ measure                    │
        ┌───────────▼────────────────────────────▼──────────────┐
        │              CompactionPolicyEngine                    │
        │ triggers: pressure_pre_step / model_switch / overflow │
        │           post_tool / idle / manual                    │
        │ per-route policy, headroom/output reserve, retries    │
        └───────────┬───────────────────────────────────────────┘
                    │ start transaction
        ┌───────────▼───────────────────────────────────────────┐
        │            CompactionTransaction                       │
        │ 1. validate range & pairing & generation CAS           │
        │ 2. checkpoint (optional required)                      │
        │ 3. append compaction/start (lock)                      │
        │ 4. summarize (cache-aligned, timeout/route fallback)   │
        │ 5. validate summary (text-only, < shadowed, not trunc) │
        │ 6. append compaction/summary + surface replacement     │
        │ 7. append compaction/end; release lock                 │
        └───────────┬───────────────────────────────────────────┘
                    │
        ┌───────────▼───────────────────────────────────────────┐
        │         ContextFactLedger / DriftGuard                 │
        │ stable facts (id, kind, text, provenance, confidence,  │
        │ valid_at, source seqs, expiry/pin); merge + re-ground  │
        └───────────┬───────────────────────────────────────────┘
                    │
        ┌───────────▼───────────────────────────────────────────┐
        │  Observability: context report / timeline / preview /  │
        │  CLI / API / Desktop status + eval harness             │
        └────────────────────────────────────────────────────────┘
```

## 5. 核心数据模型

### 5.1 事件扩展（保持旧日志可回放）

新增 log-only 事件（不直接进入模型 surface，除替换消息）：

- `context/measurement`
  - `seq`, `ts`, `request_id`, `envelope_fingerprint`, `provider`, `model`, `context_window`, `output_reserve`, `headroom`, `prompt_tokens`, `estimate_tokens`, `source` ("provider"|"estimate"|"calibrated"), `surface_tokens`, `breakdown`, `usage` (uncached_in, cache_read, cache_write, output), `anchor` (可选)
  - 用途：可回放计量、审计、模型切换/比较。
- `compaction/start`
  - `compaction_id`, `turn` (int|null), `trigger` ("pressure"|"model_switch"|"overflow"|"post_tool"|"idle"|"manual"), `source_command_id?`, `range` {start_seq, end_seq}, `shadowed_seqs_before`, `surface_generation`, `owner` {pid, boot_id}, `policy` snapshot, `checkpoint_ref?`
- `compaction/summary`
  - `compaction_id`, `summary` (text blocks), `raw_output_ref?`, `summary_sha256`, `provider`, `model`, `usage`, `source_range`, `shadowed_seqs`, `shadowed_tokens`, `summary_tokens`, `truncated` (must false for commit), `degraded` (bool), `attempts` telemetry, `cache_alignment` (bool)
- `compaction/end`
  - `compaction_id`, `turn`, `error?` {code, message}, `error_stage` ("validate"|"checkpoint"|"summary"|"commit"|"persist")
- `surface/replace`（或复用 `compaction` 投影字段；新格式使用 `surfaceOp`: `{op:"replace", start_seq, end_seq, nodes:[...]}`）
  - `compaction_id`, `replacement_kind` ("compaction"|"prune"|"restore"), `nodes`（summary user 消息或裁剪后 ToolResult 节点）, `shadowed_seqs`, `sourceEventSeqs`, `surface_generation`
- `tool/prune`（替代当前 `tool_prune` 兼容保留）
  - `prune_id`, `entries` [{original_seq, replacement_seq, call_id, chars_before, chars_after, head_chars, tail_chars, archive_ref}], `chars_removed`, `shadow_price`, `trigger`
- `image/offload`（预留给多模态 provider）
  - `offload_id`, `targets` [{seq, image_indexes}], `placeholders`, `reason`, `route_at_offload`
- `checkpoint/restore`
  - `restore_id`, `checkpoint_id`, `mode` ("inline_branch"|"new_session"), `restored_from_seq`, `created_session_id?`

所有事件带 `schema_version`; `SurfaceProjector` 必须支持 v1（旧 compaction 事件）与 v2；旧 `compaction` 事件投影保持兼容。

### 5.2 SurfaceNode

```
SurfaceNode:
  node_id: str             # event seq + kind hash, stable
  kind: "system"|"user"|"assistant"|"tool"|"summary"|"system_rebuild"
  seq: int                 # source event seq (replacement node has own seq)
  source_seqs: [int]       # original events shadowed/derived
  surface_generation: int  # monotonic counter incremented on any replace
  tokens: int              # meter price (route-specific if available)
  heuristic_tokens: int    # route-independent shadow price
  protected: bool          # system head / pinned checkpoint / active tail floor
  role_blocks: ContentBlock[]
```

不变量：
- I1: 任意 assistant tool_calls 在模型可见 surface 中必须在紧邻后续节点有齐全 tool 结果（配对不变量）。
- I2: 选区边界必须两侧配对平衡；`start`/`end` 为 surface 位置边界而非简单 seq 数值区间。
- I3: 初始系统节点不进入压缩选区；由 `RuntimePromptBuilder.rebuild()` 在边界后按当前源重建。
- I4: surface_generation 在每次 replace 后递增；任何基于旧 generation 的提交必须失败（CAS）。
- I5: 原始事件永不被删除/修改；所有 shadow 均可用 source_seqs 回放。
- I6: 最新用户请求与配置的最小 verbatim tail 始终保留（除非显式 force 且策略允许）。

### 5.3 ContextFactLedger（长期不漂移核心）

```
ContextFact:
  fact_id: str             # stable sha256(kind + normalized_key)
  kind: "user_constraint"|"decision"|"file_path"|"command"|"error_fix"|"open_task"|"acceptance"|"reference"
  text: str                # canonical compact text (verbatim for user_constraint/acceptance)
  provenance: [int]        # source seqs in raw log
  created_at: iso
  last_verified_at: iso
  source_kind: "user"|"tool"|"assistant"|"disk"
  confidence: float        # 0..1
  pinned: bool             # 关键约束/验收不可被摘要淘汰
  expires_at: iso|None     # 临时事实可过期
  supersedes: [fact_id]
  conflict_with: [fact_id]
```

机制：
- 从原始事件确定性抽取 + 摘要模型只做补充候选，候选必须带 provenance；低置信度候选不能自动升级为 pinned。
- 每次压缩从 older 区间合并事实：按 fact_id 去重；`user_constraint`/`acceptance` 永不静默改写，冲突需保留双方并标记 `conflict_with`，由模型提示澄清或人工裁决。
- 每次摘要提示明确列出 ledger 中 pinned/未过期事实 + provenance 摘要；摘要完成后校验 pinned 事实是否仍出现在摘要或 ledger 中；若摘要模型遗漏，自动回填“Verified facts”区块（可追溯）而不是让漂移发生。
- 定期 re-ground：
  - 每 N 次压缩（默认 N=4）或摘要深度超过阈值时，执行 `re-ground`：从 raw log 抽取关键事实并与 ledger 对比，校验文件路径/命令/用户约束；
  - 对 `file_path`/`command` 可选检查文件是否仍存在/命令文本是否仍匹配（只读、不可执行）；
  - 对过期/冲突事实生成 `context/drift_report`，UI/报告可见，不自动删除无冲突事实。
- summary checkpoint lineage：每份 summary 引用 `parent_summary_sha256`、`checkpoint_depth`；深度 > 6 时强制 `rehydrate_from_log`（重新压缩原始事件区间而非仅 merge 旧摘要），避免摘要的摘要漂移。

### 5.4 计量模型（ContextMeter）

职责：
- `measure(session, request_envelope) -> Measurement`
  - 输入 envelope 指纹：provider、model、system prompt hash、tools schema hash、surface generation、message sequence digest。
  - provider usage 复用规则：仅当最近成功请求的 envelope 指纹与当前完全一致，且 provider prompt_tokens 与 route-priced anchor 匹配；否则 deterministic estimate。
  - 逐节点估算：文本按可校准 heuristic（ASCII ~4 chars/token；CJK 按 ~1.5–2 chars/token 分档；JSON/tool schema 使用结构 token 近似），工具结果、system、skills、memory、project instructions、git/repo_map、goal、文件 handle、图片占位分别定价。
  - signed delta：surface 缩短时按 route 下重新定价的 anchor 计算负增量，避免 anchor 卡在高位。
  - 输出 `pressure_tokens`, `projected_tokens`, `surface_tokens`, `context_window`, `threshold_tokens`, `remaining_tokens`, `ratio`, `breakdown`, `source`, `uncertainty`（估算置信标记）。
- 所有消费者：PolicyEngine、Pruner、Compaction transaction、Report、Desktop UI、CLI `fish context`。
- 校准：记录 `estimate_tokens` 与 provider `prompt_tokens` 的偏差样本，维护 per-model 校准系数（限制在 [0.75, 1.33] 防止过拟合），在 measurement 事件中记录 source/calibrated。

## 6. 压缩策略引擎（PolicyEngine）

### 6.1 路由策略

```
RoutePolicy:
  provider, model
  context_window_source: provider_metadata|catalog|config_pin|fallback
  context_window
  output_reserve_tokens
  headroom_tokens           # default 65536, per-route override
  threshold_ratio           # default 0.8
  retain_ratio / retain_tokens  # default 0.16 of (W - O)
  max_summary_tokens
  summary_provider / summary_model  # optional explicit target
  compaction_retries        # default 1
  max_overflow_retries      # default 1
  idle_seconds              # default 0 (opt-in)
  post_tool_prune_ratio     # default 0.75
```

阈值公式：
`threshold_tokens = floor(min(W * threshold_ratio, W - O - headroom_tokens))`
保留尾部：`floor((W - O) * retain_ratio)` 或显式 `retain_tokens`。
配置解析失败（窗口 <= 0、headroom 使预算非正、retain >= threshold、重复 policy）必须 fail-fast，并在错误中给出可操作修复。

### 6.2 触发入口

- `pre_step_pressure`：请求派生前，在已提交 request header 上测量；超过阈值先 pruner 再决定是否 summary。
- `model_switch`：目标 route 与当前 route 不同时，按目标容量测量并压缩现有历史；摘要默认使用 answered route（产生最新 assistant 消息的模型），而不是新目标模型；失败保留 header 并返回 `MODEL_SWITCH_COMPACTION_FAILED`。
- `context_overflow`：provider 规范化 `CONTEXT_WINDOW_EXCEEDED` 后，允许低于常规阈值的一次最大平衡头部缩减；成功替换后仅重试一次；分类由 provider adapter 维护。
- `post_tool`：工具结果返回后若达到低水位，运行 prune-only（不调用摘要）；若 prune 后仍超阈值，交给 pre-step/next step 压缩。
- `idle`：管理员配置的 wall-clock idle 维护；在下一 user prompt 前运行 `compactNow` 语义（不忙时），避免打断活跃轮次。
- `manual`：`/compact` / CLI / API；支持 `focus` 指令和 `force`；运行中返回 `busy`；压缩期间新 prompt 排队，完成后再执行。
- `compact_region`：显式平衡区间（程序 API）；不包含系统消息；校验 tool pairing。

### 6.3 重试与稳定化

- `compaction_retries`：摘要后若仍 pressure > threshold，可再做最多 N 次（默认 1），但每次必须真正缩减（tokens_after < tokens_before）；否则终止并标记不再压缩。
- `max_overflow_retries` 默认 1；overflow recovery 不计入普通 pressure retries。
- 任何摘要/裁剪失败：保留最近持久 surface；已完成的 prune 可以保留（可回放），未完成的 summary 不提交。
- 循环保护：同 turn 最多 `max_compactions_per_turn`；同一 compaction 链连续无缩减达到 2 次则打开 `compaction_stalled` 警告并要求人工/下一次用户消息后再试；不无限自旋。

## 7. 事务协议（CompactionTransaction）

状态机：
```
IDLE -> VALIDATING -> CHECKPOINTING -> LOCKED(start) -> SUMMARIZING
     -> VALIDATING_SUMMARY -> COMMITTING(summary+replace) -> ENDING -> IDLE
                                       └─ FAILED -> ENDING(error) -> IDLE
```

步骤：
1. 校验：
   - session 无 active 未闭合 start（否则 `busy`）；
   - 选区有效、工具配对平衡、不含初始 system；
   - 记录 `base_generation`、`base_surface_digest`；
   - 检查 checkpoint policy。
2. 检查点（可选 required）：
   - 原子写检查点（0600、sha256、schema version），失败时 required -> `checkpoint_failed`，不写 start。
3. 追加 `compaction/start`（持久锁）：
   - 若持久化失败返回 `persistence`；
   - 注意：这是 lock，后续任何入口看到 active start 必须拒绝/排队；resume 时 orphan start（无 end 且早于最新 session seed）标记 stale 并生成 `compaction_failed` 记录。
4. 摘要：
   - 通过 SummaryRunner（timeout/route fallback/refusal/overflow/cooldown）或 cache-aligned replay；
   - 输入保留真实 role；产物必须纯文本；捕获 usage/route/maxTokens。
5. 校验摘要：
   - 为空/refusal/截断（finish=max_tokens 或内容触顶）-> `summary` 错误，不提交替换；
   - 计算 framed summary tokens；必须 `framed_tokens < shadowed_tokens`，否则 `summary_not_smaller` 拒绝提交（fail-closed）；
   - 重新计算 base surface digest 与 generation；若变化 -> `changed`，不提交；
   - 校验 pinned facts 未被摘要遗漏（由 DriftGuard 回填/拒绝依赖策略）。
6. 提交：
   - 追加 `compaction/summary`（含 shadowed_seqs、usage、source event seqs、parent_summary、depth）；
   - 追加 surface replace 节点（用户消息带 checkpoint preamble + `<compacted-summary>`；旧日志兼容映射到现有 `compaction` 投影）；
   - 记录 `surface_generation += 1`；
   - 立即 flush；commit 失败 -> 记录 `commit` 错误并进入 ENDING(error)。
7. 结束：
   - 追加 `compaction/end`（成功或错误）；
   - 释放进程内/文件锁；
   - 通知 UI/指标/事件总线；
   - 更新 usage/v5 meter 的 anchor（surface replacement generation 已前进）。
8. 崩溃恢复：
   - 启动/打开 session 时扫描未配对 `compaction/start`：
     - 若存在后续 `compaction/summary` 但无 end：按事件状态修复/补 end 或标记 `interrupted`（不重复提交 summary）；
     - 若只有 start：标记 orphan，发出 `compaction/end(error="orphan_start")`，允许后续手动 compact；
     - 不自动删除原始事件；checkpoint 保留。

## 8. 摘要引擎（SummaryEngine）

### 8.1 Cache-aligned 摘要输入

- 默认构造摘要消息为：
  1. 当前系统头（派生自 session surface 的 system/message，含工具声明作为 tools 参数）；
  2. 被选中的历史 surface 消息（真实 role，tool_calls/tool 配对完整）；
  3. 最后追加 user 指令（固定 CONTEXT CHECKPOINT COMPACTION 指令 + 用户 focus 指令 + 结构化 schema 要求）。
- 不新建独立“摘要 system prompt”作为首条；如果 provider 不支持 tools 参数，摘要调用省略 tools 但保持 message 前缀不变；若工具 schema 敏感，支持脱敏/最小化配置但记录 cache_alignment=false。
- 摘要指令保留 Fish 的结构化 headings 与“保留用户原话/路径/命令/错误/未完成任务”要求，并加入 DSH/Claude 风格 preamble 与 `<compacted-summary>` 框架。
- 摘要输出：只接受 text blocks；图片/工具调用输出视为失败；`finish_reason=max_tokens` 视为失败（fail-closed）。
- deterministic digest：仅当 `context_degraded_fallback=true` 且用户/配置显式允许；事件 `degraded=true`、摘要带 `[[DEGRADED DETERMINISTIC SUMMARY]]` 可见标记；默认关闭。不允许 degraded summary 被当作正常 checkpoint 静默继承；UI 显示黄色告警，下一次压缩优先从原始日志 rehydrate。

### 8.2 摘要路由与韧性

- 默认摘要 route = 产生最新 assistant 消息的 route（answered route）；显式 `summary_provider/model` 覆盖；未路由过请求则报错提示配置或先路由。
- SummaryRouter 支持：timeout（daemon worker + cancel signal）、备用 route 列表、refusal/empty/overflow/auth/quota 分类、overflow 减半重试、timeout streak/cooldown、telemetry、max attempts；禁止无界重试。
- 摘要模型切换失败：保留原 header 与已完成缩减（prune 已持久化）；返回明确错误 `SUMMARY_ROUTE_FAILED`；不静默使用主模型无记录。
- 摘要缓存指标：记录 `usage.cache_read_tokens` / `cache_write_tokens` 到 `compaction/summary`；报告显示 cache 命中率。

### 8.3 摘要合并与深度

- `parent_checkpoint_id` / `parent_summary_sha256` / `checkpoint_depth` 写入 summary 事件。
- 合并旧摘要与新区间：按 fact ledger 对齐，不简单拼接文本；pinned facts 与未解决冲突必须保留。
- depth > 6：强制 `rehydrate`：以 raw log 中父级 checkpoints 之前原始事件为源重新摘要，避免反复摘要旧摘要导致漂移；rehydrate 作为 `trigger="rehydrate"` 事务，记录来源范围。
- summary 内容大小硬上限 `max_summary_chars`；超限时不是 `[summary truncated]` 提交，而是触发重试/失败（fail-closed），或降级配置允许截断且标记 degraded。

## 9. 工具结果与归档（ToolResultManager）

- 结构化模型：即使 provider 文本化，内部保留 ToolResult blocks（text/attachment refs），pruner 按 head/tail 保留：默认 threshold 8192 chars、head 4096、tail 1024，中间 `[... tool result middle pruned ...]`；不拆 UTF-8/UTF-16 代理对，尽量不拆行/JSON 结构。
- 原始结果永久保存在 append-only session log + 可选 artifact 文件（`artifacts/<session>/tools/<seq>-<name>.txt` 0600），stub 带：
  - `archive: <path>`（若落盘）
  - `recover with session_search(session_id=..., role_filter='tool', detail='full')`
  - `shadow_price`/`chars_before`.
- 保护：`skill_view` 正文默认不裁剪；裁剪时 stub 带 `Skill Safety Rule` 重载标记；敏感内容先脱敏（沿用现有 redaction）。
- 触发：仅在 pressure 或 post_tool_prune 阈值满足时运行；prune 后重新用 ContextMeter 测量；若低于阈值，跳过 summary（节省一次模型调用）。
- 影子价格：`tool/prune` 事件记录 `chars_removed`、`shadowed_tokens_before/after`，供 meter 计算负增量；不得改变其他工具结果顺序/元数据。
- 图片/多模态扩展：定义 `image/offload` 事件和占位文本协议；当 provider 支持视觉 token 时，超预算图片按顺序 offload 为 path 占位并可重试；provider 不支持视觉时默认不内联 base64，仅元数据；token meter 按声明价格/占位计价。

## 10. 检查点、恢复与分支

- `ContextCheckpointStore` 升级：
  - 保存完整 surface snapshot（nodes + generation + shadow refs + fact ledger + policy snapshot + checksum + created_at + parent_checkpoint_id）；
  - 保存压缩前/后双检查点（before required 可选，after 用于对比）；
  - retention 按会话保留最近 N 份 + 关键 milestone（pinned facts 变化/手动）；加密/权限 0600；
  - `restore` 不重写原日志：创建 `checkpoint/restore` 事件，投影为新的 surface 起点（或 fork 新 session），保留原始历史可追溯；支持 CLI `fish context restore --session <id> --checkpoint <id> --mode branch|new-session` 和 API；restore 前 verify checksum/generation。
- 崩溃恢复：
  - 启动扫描 orphan compaction/start、未闭合 tool_prune/replace（单事件原子）、损坏 checkpoint（checksum mismatch -> 标记 corrupt，不加载）；
  - session log 仍保留既有 torn-tail 恢复 + corrupt backup。
- 用户可控 rewind：桌面端上下文报告提供 checkpoint 列表、摘要差异预览、restore/fork 按钮；恢复前确认 destructive action。

## 11. 观测与报告

- `ContextReport` v2：
  - `measurement`: pressure/projected/surface tokens, window, threshold, remaining, ratio, source, uncertainty, breakdown {system, tools, skills, memory, project, git, repo_map, goal, history, summary, tail, files, images}
  - `compaction_timeline`: 最近 N 次事务 {compaction_id, trigger, auto_reason, started_at, duration_ms, provider/model, attempts, tokens_before/after, reduction, degraded, fail_reason, checkpoint_ref, parent_depth}
  - `facts`: pinned/active/conflict/expired 统计与列表（可脱敏）
  - `health`: orphan_start_count, stale_lock_count, last_compaction_result, last_drift_report_at, cache_hit_rate
- CLI：
  - `fish context`（增强 JSON/text）、`fish context timeline`、`fish context restore`、`fish context simulate`（对给定消息/文件估算，不写日志）、`fish context drift-check`
- Desktop：
  - Settings/Overview 上下文卡片：占用进度条、分类条、压缩时间线、摘要预览、checkpoint/restore 入口、degraded/错误 badge；Chat 头部小上下文占用 indicator。
- 事件与指标：结构化日志字段；不打印密钥/凭据；摘要预览经脱敏。

## 12. 长期不漂移评测与验收

### 12.1 评测集（必须可重复、离线、无外部服务）

- `long_horizon_facts`：150+ turns、50+ seeded facts（用户约束、文件路径、命令结果、决策、未完成任务）、10+ 次压缩；至少 3 次跨模型切换/窗口变化；注入错误摘要/超时/截断/崩溃。
- `drift_adversarial`：矛盾用户要求、旧事实过期、工具结果伪造 `[USER]:`、重复事实不同措辞、长文件内容注入。
- `recovery_fault_injection`：在 checkpoint、start、summary、replace、end 各阶段注入异常/进程重启模拟；断言历史一致、无 orphan 丢失、可 restore。
- `cache_and_cost`：比较摘要请求 cache_read/write、token overhead、调用次数。
- `multimodal`（可选，provider 支持时）：图片 offload 后占位、恢复、token 计费。

### 12.2 验收指标（建议阈值，需评审确认）

- Fact retention：pinned/constraint/acceptance 在 10 次压缩后 100% 保留且 provenance 可追溯；普通事实 ≥95% 保留（在有效期内）。
- Drift rate：冲突/过期事实被识别并标记 ≥95%；无来源摘要事实 <1%。
- Transaction safety：故障注入下 0 次“已提交但 corrupt/重复 summary”；100% orphan start 可检测并可恢复。
- Token accuracy：有 provider usage 时下一次测量误差 ≤5%；无 usage 时估算与 provider 偏差记录并校准，CJK 场景偏差改善 ≥30%（相对 char/4 baseline）。
- No-shrink：摘要不小于选区时 100% 拒绝提交（除非显式 degraded + 用户确认）。
- Latency/overhead：压缩决策（非摘要模型调用）本地 p95 < 50ms（1000 surface nodes）；摘要超时遵守配置上限（±合理调度误差）。
- Recoverability：任意阶段崩溃后，session 可打开、可诊断、可恢复到最近 verified checkpoint；原始事件不丢。
- Backward compatibility：旧 session 日志/旧 compaction/tool_prune 事件可无损回放；已有 595 tests 全绿且新增不变量测试/故障注入测试通过。
- UX：压缩期间不阻塞用户输入；排队/取消/错误有明确中文提示；桌面端可看占用/最后压缩/降级状态。

## 13. 分阶段实施计划（建议）

Phase 0：基线与契约（不改变行为）
- 固化 `ContextMeter` 接口 + envelope 指纹 + 测量事件 schema 草案；旧日志双读投影；新增 `context simulate` shadow 模式；补齐 current tests 的 invariants 覆盖。

Phase 1：事务化与 fail-closed（稳定性/健壮性核心）
- 引入 `compaction/start|summary|end` + `surface/replace` + generation CAS + orphan 恢复；实现 summary < shadowed / 截断拒绝 / range changed 拒绝；checkpoint 接入事务；保留旧 `compaction` 投影兼容。
- 删除/关闭静默 deterministic fallback（改为显式 degraded 配置）；解决 R1/R2/R3 的一部分。

Phase 2：统一 ContextMeter + policy engine（计量/策略）
- 迁移 usage tracker 到 ContextMeter；per-route policy/headroom/output reserve/threshold formula；模型切换触发压缩；answered-route；compaction_retries；tool pruner 与 meter 统一判定（可跳过摘要）；CJK/结构估算校准。

Phase 3：缓存对齐摘要 + 工具裁剪/归档（质量/性能）
- 摘要回放 system/tools/shadowed messages，最后指令；maxTokens 截断 fail；结构化摘要 + fact ledger merge；head/tail pruner + artifact archive + shadow price + 恢复指针；skill/image 保护；多模态 offload 接口（provider 能力 gating）。

Phase 4：DriftGuard + 恢复/分支 + 观测（长期运行）
- ContextFactLedger、checkpoint lineage/depth rehydrate、re-ground、drift report；checkpoint restore/branch CLI/API/Desktop；context timeline/preview/occupancy UI；CLI simulate/drift-check。

Phase 5：评测与上线门禁
- 长程评测 harness、故障注入、性能基线、文档与迁移；shadow/灰度开关与回滚预案；独立评审与最终验收。

## 14. 风险与取舍（设计阶段）

- 复杂度上升：事务/surface 投影/计量/ledger 四层叠加会增加维护成本；必须保持单包清晰接口、严格不变量测试、避免复制 DSH 的插件生态。
- 兼容性：旧 session 投影和旧 `compaction`/`tool_prune` 事件必须双读；schema 版本化，禁止破坏性迁移。
- Fail-closed 体验：默认拒绝劣化摘要可能让长任务停在“无法压缩”状态；必须提供清晰 UI/CLI 错误、手动重试/切换摘要模型/显式 degraded 选项。
- 摘要模型选择：answered-route 在新模型切换时可能不可用/已失效；需明确 fallback 与用户提示，避免死锁。
- Fact ledger 抽取误差：确定性抽取可能漏/错；所有自动事实需 provenance，冲突不自动裁决，评测要测误报与漏报。
- 安全：摘要是新的数据出口；必须脱敏/凭证过滤/敏感路径不展开/摘要预览权限控制；checkpoint/archive 0600。
- 性能：replay 计量 O(surface) 每步可能对超长历史有成本；需增量 fold + 持久 hook 检查点，保留周期全量验证。

## 15. 待用户确认的问题

1. 是否同意 Phase 1 优先实施“fail-closed 事务化压缩 + 旧日志兼容”，再进入 meter/policy 重构？
2. deterministic digest 是否默认禁用（仅显式配置 `context_degraded_fallback=true` 时启用）？
3. 摘要模型路由默认 answered-route，还是默认固定配置的 summary model？
4. 桌面端是否需要 Phase 4 的占用率/压缩时间线/restore UI 作为首期验收的一部分？
5. 长程评测的阈值（事实保留/漂移/延迟）是否按 12.2 的表作为门禁？

---

附：本设计稿为 PROPOSED，需用户批准后进入 task-planning/实施；评审意见见 `docs/CONTEXT_MANAGEMENT_V2_REVIEW.md`。

---

## 16. v1.1 评审强制修订（用户已批准方向，按本修订实施）

以下修订吸收 `docs/CONTEXT_MANAGEMENT_V2_REVIEW.md` 的 P0/P1 意见，作为实施基线：

1. **单一提交点**：compaction 事务事件收敛为 `compaction/start` → `compaction/commit` → `compaction/end`；摘要、替换节点、shadowed_seqs、range、generation 校验元数据都在 `compaction/commit` 一个事件中原子提交。`compaction/start` 仅持有锁并记录 base_seq/base_surface_generation；`compaction/end` 只负责释放锁与记录错误/成功结果。无 commit 的 start 视为 orphan/failed。
2. **Fail-closed 与恢复阶梯**：默认 `context_degraded_fallback=false`；摘要截断、refusal/empty、未缩小（framed summary tokens >= shadowed tokens）、范围/generation 变化、检查点 required 失败均不提交。自动压缩失败发出 `compaction_blocked`（含 code/remediation），本 turn 不重复尝试；可选先尝试 prune-only；请求继续并携带 `context_pressure_warning`；provider 溢出且无法恢复时返回明确 `context_overflow_unrecoverable`。
3. **摘要 tools/cache 对齐开关**：`summary_send_tools` 默认仅在 provider 能力允许禁止 tool_choice 时发送；否则不发 tools 并记录 cache_alignment=false。摘要输出出现 tool_calls/图片/空文本视为失败；`finish_reason=max_tokens` 或内容截断视为失败。
4. **FactLedger 进入 v2 后置阶段**：仅允许带 provenance 且能在原始事件定位的 fact 成为 verified/pinned；无 provenance 的模型候选隔离为 unverified；有 pinned/总预算上限；冲突保留双方。Phase 1 不实现 ledger，仅保留扩展点。
5. **ContextMeter 单写者与增量**：Phase 2 接入；ContextUsageTracker 在迁移期仅作为 provider usage 输入，不再作为决策源；measure 需增量 fold + 持久 anchor，并定义性能预算。
6. **选区/配对/路由/安全**：tool pairing 修复算法写入实现契约；summary route 解析记录来源（explicit > answered-route > last routed header > agent options）；摘要输入前对工具输出脱敏，摘要预览脱敏；队列/取消语义在 Thread 层定义。
7. **Restore/Branch 与 v1 兼容**：Phase 4 实施 restore，必须先 verify checkpoint；不重写原始日志，branch/new-session 模式保留 parent 关系；v1 旧 `compaction`/`tool_prune` 事件继续可投影，595 现有测试必须保持通过。
8. **分期边界**：Phase 1 仅交付事务化事件 + fail-closed + 恢复阶梯 + 兼容 + 故障注入；不混入 ContextMeter 重构、FactLedger、UI 大改。

批准记录：用户于本轮对话明确回复“批准”；本 v1.1 视为批准范围内的评审强制修订；Phase 1 作为首个实施里程碑。

### 16.1 事件命名兼容说明

实现采用旧事件名 `compaction` 作为**单一提交事件**（语义等同 v1.1 中的 `compaction/commit`），以保持 `SessionLog.messages()` 与既有 595+ 测试、桌面 API、CLI 的 v1 投影兼容。事务事件为 `compaction/start` → `compaction`（提交，携带 compaction_id/base_generation/surface_generation/shadowed_seqs/shadowed_range/start_seq/trigger/degraded）→ `compaction/end`。`compaction/start` 仅锁；`compaction/end` 仅释放锁与记录错误/成功。`compaction/start`/`compaction/end` 不进入模型投影。
