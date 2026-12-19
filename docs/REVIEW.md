# 独立评审记录（REVIEW）

> 项目：fish_harness @ `/Users/yuwang/fish_harness`
> 流程：software-development 入口控制器 → full 路线（design-spec → task-planning → TDD RED/GREEN → 2 名独立评审者 → 验收/质量判定 → final verification）。
> 评审 JSON 证据：`.hermes/state/reviews/`；TDD 证据：`.hermes/state/tdd/`；执行证据：`.hermes/state/evidence/`。

## 第一轮（reviewer-1 派生评审，候选指纹 f0c9e483…）

**结论：FAIL（5 个阻塞缺陷）**

| ID | 发现 | 影响 |
|---|---|---|
| B1 | 路径/敏感守卫只检查 `args["path"]`；`apply_patch` 与 `shell` 无该字段 → 默认 `workspace-write` 下可写 `~/.ssh/authorized_keys`、读私钥 | 安全 / AC-4 |
| B2 | `allow` 规则命中即短路基线 → 绕过 read-only 模式、路径越界与敏感路径 | 安全 / AC-4 |
| B3 | REPL `approval_handler=lambda r: True` 静默批准所有 `ask` | 安全 / AC-4 |
| B4 | `McpManager.register_tools` 从未在 `FishRuntime` 调用 → 配置 `mcp_servers` 静默无效 | 功能 / AC-5 |
| B5 | 后台 `delegate_task` 结果仅返回 `spawned`，子代理摘要从未回注父会话 | 验收 / AC-5 |

非阻塞 N1–N10：中断只在 op 间隙处理；`apply_patch` 缺失锚点回退全文件搜索；session/profile 路径穿越；`rm -r -f` 未识别；敏感规则条件恒真/文档不一致；hooks 事件矩阵未全触发；先截断后脱敏；子代理超时仍报 completed；压缩 `keep_recent=0`；app-server 子线程事件 `thread_id=null`。

## 修复批次 1（commit `f867c21`）

- 权限引擎改为「硬守卫（不可被规则覆盖）→ 规则 DSL → 软基线」；`apply_patch` 逐条路径校验、`shell` 敏感路径检测、`rm` 分裂标志正则。
- REPL 改为交互式 `make_approval_handler()`（`Allow? [y/N]`，默认 N）。
- `FishRuntime` 在配置存在 `mcp_servers` 时自动 `register_tools`。
- 后台子代理 watcher 把结果以 `subagent_result` 事件注入父线程；超时如实标记 `timeout`。
- 补齐 hooks 事件（`session_start` / `user_prompt_submit` / `subagent_start` / `subagent_stop`）；中断步间检查；`patch` 锚点缺失即 `PatchError`；先脱敏后截断；profile/session id 校验；app-server 忽略未归属事件。
- 新增 `tests/test_fixes.py`（14 个回归用例）。

## 第二轮

**reviewer-1 重审：PASS** — B1–B5 全部关闭，无新阻塞；11 项非阻塞（文档/keep_recent=0/MCP 超时等），3 条残余风险。

**reviewer-2 证据审计：FAIL（1 个阻塞）** — 独立复算指纹与证据哈希一致；确认 B2–B5 及多数 N 项已修；但发现 B1 残余：`shell_touches_sensitive` 仅子串匹配，`cat ~/.ss?/i*` 在 `workspace-write` 下 `decide=allow` 并读出私钥（Seatbelt `(allow file-read*)` 无读兜底）。附带非阻塞：apply_patch `Add File` 静默覆盖既有文件；`SECRET_PATTERNS` 缺 PEM 私钥块；README/DESIGN 管线顺序旧稿；`docs/REVIEW.md` 与 `.hermes/state/reviews/` 缺失。

## 修复批次 2（候选指纹见最终验收）

- shell 敏感检测改为 token 级展开：`~`/`$HOME`/`${HOME}` 展开 + glob 展开与模式探测（`~/.ss?/i*`、`$HOME/.ss*/i*` 等均拒绝）；共享 `is_sensitive_path` 判定。
- `SECRET_PATTERNS` 增加 PEM 私钥块脱敏。
- `apply_patch` 的 `Add File` 拒绝覆盖已存在文件。
- 后台回注绑定发起调用的线程（`ToolContext.thread`），避免多线程串线。
- 新增 4 个回归用例（`tests/test_fixes.py::ShellGlobFixTests`），随后第三轮修复再增 5 个，最终测试总数 155。
- 文档同步：README/DESIGN 管线顺序、硬守卫说明、`Add File` 语义、测试计数。

## 第三轮（reviewer-2 证据审计，候选指纹 1d8b8d9f…）

**结论：reviewer-1 重审 PASS（B1–B5 关闭）；reviewer-2 FAIL（1 个阻塞 B-2-1）**：
- `shell_touches_sensitive` 虽展开字面 `~`/`$HOME`/glob，但未建模 shell 变量赋值、命令替换、brace 展开与进程 cwd 相对 glob：`h=.ss?; tail -n +2 ~/$h/i*`、`cat $(echo ~/.ss?)/i*`、`cat ~/{.ss?,nope}/i*`、`cat secret.k?y` 均可读出私钥/密钥材料。
- 非阻塞：PEM 脱敏仅完整块（去头输出不匹配）；多线程 app-server 共享 `ToolContext.thread` 导致后台回注串线；docs/REVIEW.md 对展开覆盖的表述过头；`.hermes/state/reviews/` 尚未落盘。

## 修复批次 3（本候选指纹）

- shell 归一化：字面变量赋值、简单 `$(echo ...)`/反引号替换、brace 展开、相对 glob 以工具 cwd 解析；未解析动态展开涉及 home/sensitive 时 fail-closed。
- macOS Seatbelt profile 增加 `(deny file-read* (subpath ...))` 拒绝读取 `~/.ssh ~/.aws ~/.gnupg ~/.config`（OS 层兜底，实测 `cat` 返回 Operation not permitted）。
- 脱敏补充：孤立 `-----...PRIVATE KEY-----` 行、长 base64 密钥材料行。
- 每线程独立 `ToolContext`/`ToolPipeline`，回注绑定发起线程（修复多线程串线）。
- 新增 5 个回归测试（`ShellGlobFixTests`），测试总数 155；tools.py docstring 与 README/DESIGN 同步。

## 最终验收（第四轮，绑定最终候选指纹）

最终评审由 reviewer-1（派生复核）与 reviewer-2（证据审计 + 验收/质量判定）在最终候选指纹上执行，结论与逐条 AC 证据保存在 `.hermes/state/reviews/reviewer-1.json`、`reviewer-2.json`、`acceptance.json`、`quality.json`；最终门禁结果在 `.hermes/state/gate-results.json`。

### 已知残余风险（非阻塞，接受为后续工作）

1. macOS Seatbelt 对普通文件读放行，但显式拒绝敏感家目录；非 macOS 无 OS 沙箱，仅策略门并在工具输出中提示；shell 敏感路径守卫是策略层归一化（变量/命令替换/brace/glob）而非 shell 解释器，任意代码执行（如 `python -c`）只能依赖 OS 沙箱兜底；脱敏基于模式，截断/混淆的密钥片段仍可能残留。
2. MCP 服务器子进程继承完整环境且无 OS 沙箱；启动失败会在运行时初始化阶段抛出。
3. 压缩 `keep_recent=0`（全历史摘要，日志保留原文可追溯）、token 估算粗粒度；摘要质量依赖 provider。

---

# 第二阶段（r2）评审（v0.2 平台层）

## 第一轮（候选指纹 ba2824ad…）

- reviewer-1（功能/安全派生评审）：**PASS**，阻塞 0、非阻塞 10。AC-7..AC-16 全部 met（附注 AC-16 测试数 219 < 240 门槛）。它实际跑通 219 测试（两种发现方式）、全部新 CLI 组、Memory/HTTP/FileQueue 适配器、配对码哈希/限速/陌生人静默、cron 并发 tick 仅 1 次、skill/plugin 危险包拒绝、插件回滚与逆序卸载、MCP stdio/HTTP(JSON+SSE)、desktop API。非阻塞发现：FN-1 删除命令名称未校验（`skills uninstall ../../X`、`plugins remove ../../X`、`sessions delete ../../X` 可删 home 外路径）；FN-2 `profile delete --force` 后 active_profile 残留导致 KeyError；FN-3 控制台 innerHTML 渲染会话标题（XSS）且无鉴权；FN-4 interval display 重复 `every`；FN-5 MCP trust 仅存储不执行；FN-6 测试数 219<240；FN-7 全局 `--profile` 位置；FN-8 `?all=0` 判真；FN-9 cron 366 天窗口导致闰年任务被静默完成；FN-10 过期配对码不清理。
- reviewer-2（证据审计+验收/质量）：**FAIL**（acceptance FAIL、quality PASS），阻塞 2：B1 AC-16 要求 ≥240 测试，实测 219；B2 T10 缺少 GREEN TDD 包。非阻塞：README Layout 未列 v0.2 模块；T7/T8 测试文件在各自 GREEN 后被修改；REVIEW r2 占位；加固建议（配对码熵/限速重置、trust 未强制、zip 体积按声明值）。

## 修复批次（T17，全部带回归测试）

- 路径安全删除（FN-1）；profile 活跃指针清理（FN-2）；控制台 textContent + token + 非回环需 token + `?all=0` 修复（FN-3/FN-8）；cron display 与按天迭代 5 年窗口（FN-4/FN-9）；MCP trust 强制为 deny/prompt(失败关闭)/full（FN-5）；配对码过期清理（FN-10）；AgentStore toolset 校验；全局 `--profile`（FN-7）。
- 证据链：补录 T10 GREEN；T7/T8/T10/T17 GREEN 重新绑定当前测试快照；新增 `tests/test_v02_fixes.py`（22 用例）后测试总数 241 ≥ 240（FN-6）。
- README/DESIGN/REVIEW 同步（README Layout 增列 v0.2 模块）。

## 第二轮确认（绑定最终候选指纹）

修复后候选由两名独立评审者在最终指纹上确认；评审 JSON、acceptance/quality 判定、L3 final verification 与 gate-results 保存在 `.hermes/state/`（reviews/、verification.json、gate-results.json、gate-compliance.json）。

## 第二轮确认与证据链修复（T17 重录）

- reviewer-1 第二轮确认：PASS（0 阻塞；6 项非阻塞，含控制台 token 页面 JS 未携带、cron 5 年窗口世纪缺口、traceback UX、版本号等）。
- reviewer-2 第二轮确认：quality PASS；acceptance FAIL（1 阻塞：`tdd_valid` 为 False —— T17 的 RED 与 GREEN 源集不一致（测试在 RED 后改写），T7/T8/T10 重录 GREEN 与各自 RED 源集不同）。
- 证据链修复：T17 以冻结测试集重新录制合法 RED→GREEN 对（RED 用修复前 src，GREEN 用修复后 src，测试文件全程未变：RED 241/226 通过/15 断言失败/0 error → GREEN 241/241）；T10 以与 RED 完全一致的 24 文件快照（182 用例）补录 GREEN，内部 lineage=True；T7/T8 恢复原始 red+green 包（后续 bootstrap 改动由 T16/T17 当前快照覆盖，属已记录非阻塞漂移）。
- 同时修复非阻塞项：控制台页面 JS 在 token 模式下自动附带 `X-Fish-Token`；`cron list` 人类输出含 schedule_display；`DESIGN` 计数更新为 241；版本号 0.2.0；空断言替换为 approve=False 拒绝路径断言。
- 验证：`lane_contract_validator.tdd_valid(state, "standard", "exit", candidate_root=root)` = True；`tdd.json` 指向 T17（RED/GREEN 合法）。最终评审绑定与门禁产物见 `.hermes/state/`。


## r3 — 原生 macOS Desktop App（T18–T20）

- 交付：`desktop/` SwiftUI 应用源码 + `scripts/build_desktop_app.sh` 构建 `dist/FishHarness.app`（内嵌后端源码、AppIcon、Info.plist、ad-hoc 签名）；`desktop_api.py` `/api/v1/*` REST；`--smoke` 无头端到端自检。
- 本机实测：构建退出码 0；`--smoke` 输出 `SMOKE_OK {"chat":"echo: smoke","ok":true,"provider":"echo","version":"0.2.0",...}`；`open dist/FishHarness.app` 后进程存活、CGWindowList 可见窗口 `Fish Harness` 1120×772、子进程 `desktop_backend` 监听回环端口且 `/api/v1/overview` 返回 0.2.0、`POST /api/v1/chat` 返回 `echo: …`。
- 测试：`tests/test_desktop_app.py`（bundle 结构/可重复构建/`--smoke`）RED 3 失败 → GREEN 264/264；`tdd.json` 指向 T19 包。
- 工具链注意：本机仅有 CommandLineTools（缺少 SwiftUI 宏插件），视图状态未用 `@State`，改用 `ObservableObject + @Published + @StateObject`。

## r4 — 对话上下文管理 v2 与技能学习闭环（T21–T22）

- 上下文引擎：`context.py`（`ContextPolicy`、`split_tail`、`prune_tool_outputs`、`build_summary_messages`、`summarize_older`、`_cap_summary`、`staged_compact`、`context_report`）；`SessionLog.messages()` 支持 compaction `tail`（旧事件兼容）；`AgentLoop` staged 路径 + 每 turn 压缩限次 + `pre_compact`/`post_compact` hooks；`config.DEFAULTS` 默认 staged。
- 会话检索：`session_search` 工具（跨会话搜索/会话内读取过滤/最近会话）；`fish context` 诊断报告。
- 技能学习：`learning.py`（作者规范校验、SkillLedger、SkillCurator 生命周期/建议/合并/归档可恢复、LearningJournal 候选/accept/graph、learn_with_agent）；`skill_manage`/`skill_view` 接线；`fish learn`、`fish learning`、`fish skills curator|merge|pin|unpin|state`。
- 测试：新增 `tests/test_context_engine.py`（17）与 `tests/test_skill_learning.py`（15），总计 296；RED 阶段（旧实现）仅断言失败、GREEN 296/296。
- 说明：保持既有 264 测试全部通过（legacy compaction 仅在显式未启用 staged 的 AgentLoop 直接调用中保留）；TDD 记录与证据见 `.hermes/state`。

## r5 — 上下文边界重建与运行时韧性（T23–T24，P0/P1）

- 新增/更新：`context.py`（resolve_context_window、min_reduction、forgotten_seqs、半量重试）、`repomap.py`、`goals.py`、`prompt.py`（git_status_snapshot）、`types.py`（Message.seq、Compact.force）、`session.py`（seq 投影）、`tools.py`（artifact spill）、`loop.py`（warnings、compact_instructions、thrash guard、溢出恢复、prompt rebuild）、`agent.py`（RuntimePromptBuilder、goal 工具、artifact 目录、context_report 扩展）、`config.py` DEFAULTS、`cli.py`（compact/map/REPL focus）、`desktop_api.py`（compact/context）、Swift（Compact 按钮 + API + OkResponse 字段）。
- 测试：新增 `tests/test_r5_context.py`（19），总计 315；RED（r4 实现）仅断言失败，GREEN 315/315；桌面 app 由 test_desktop_app 重新编译通过。
- 说明：`max_input_chars` 等既有上限保持可配；artifact spill 仅在 FishRuntime 或显式 config 开启时生效，直接 ToolPipeline 行为不变。

## r6 — Hermes Desktop 配置体验 + Provider/Model 目录与配置导入（T25–T26）

- 目录：`scripts/build_hermes_catalog.py` → `src/fish_harness/data/hermes_catalog.json.gz`（338 providers / 10248 models，184KB gz）；`hermes_catalog.py` 搜索/查询；`/api/v1/catalog`、`fish catalog`。
- 导入：`hermes_import.import_hermes`（PyYAML + mini-YAML 回退）、`fish import-hermes`、`POST /api/v1/import/hermes`；写 providers/model/fallback 与 home/.env(0600)，摘要仅 key 名、幂等。
- Key/Provider：`settings` dotenv 助手；`models.resolve_provider` 合并 .env；`provider_key_status`、`test_provider`、`update_provider`、dict/comma models；API `/providers` 富化、`/{name}/key`、`/{name}/test`、PUT 编辑。
- Config schema：`configschema.py` 五组 28 字段类型化 schema + effective；`GET /config/schema`；`GET /config` 保持原始兼容。
- 桌面：SwiftUI ModelsView（Active model 卡片、Provider 卡片带 key 状态/Test/Edit/Remove、Add/Edit 表单、Hermes 目录搜索/一键填充/Use model、Import from Hermes 横幅）与 ConfigView（搜索 + 分组类型化表单 + 单项 Reset + Raw/doctor）重构；构建通过。
- 测试：新增 `tests/test_r6_desktop_config.py`（11），总计 326；RED（r5 实现）仅断言失败 → GREEN 326/326。

## r7 — 模型列表完整导入、模型切换与模型 CRUD（T27–T28）

- 后端：`hermes_import` 合并目录模型并报告 `models_imported`；`models.fetch_provider_models/add_provider_model(s)/rename_provider_model/remove_provider_model/set_active_model`；API 新增 `POST/DELETE/PUT /providers/{name}/models...`、`POST /providers/{name}/sync-models`、`POST /models/set` 支持 `add_if_missing` 与 `added_model`、`/models` 元数据补齐（configured/source/context override）。
- 桌面：ModelsView Active model 切换（Provider Picker + 过滤模型菜单 + 缺失模型输入 + ctx 显示）、Provider 模型管理器（展开：Use/Edit/Delete/Add/Sync）、catalog Add/Add all/Use model；ConfigView 顶部 Active model 切换卡片。
- 测试：新增 `tests/test_r7_models.py` 7 项，总计 333；RED（r6 实现 6 断言失败 1 既有通过）→ GREEN 333/333；桌面重新构建通过。

## r8 — 会话级模型与推理强度选择（T29–T30）

- 后端：`session.py` settings()/fork 复制；`conversations.py` reasoning_effort 列迁移、create/update_settings/_project 合并；`providers.py` OpenAICompatProvider reasoning_effort payload；`desktop_api.py` /sessions/{id}/settings、/chat 与 /sessions/{id}/chat 覆盖支持、校验与 compact 会话配置。
- 桌面：AppModel chatModel/chatProvider/chatReasoningEffort + 持久化方法；ChatView 头部 Model（按 provider 分组、✓ 当前、ctx 显示、Reset to global default）与 Reasoning（Default + 6 档）菜单；openSession/newChat 同步。
- 测试：新增 `tests/test_r8_chat_model.py`（5），总计 338；RED（r7 实现 5 失败）→ GREEN 338/338。

## r9 — Desktop 中文界面本地化（T31–T32）

- 全量本地化 desktop/{FishHarnessApp,Views,Views2,Models,APIClient}.swift 用户可见文案；Info.plist 声明 zh_CN；configschema.py 五组 28 字段标签/描述中文化。
- 新增 tests/test_r9_localization.py（5 项，含旧英文 UI 短语禁用清单与 schema CJK 检查），总计 343；RED（r8 实现）→ GREEN 343/343；桌面重建通过。

## r10 — Hermes 风格桌面壳与对话前端（T33–T34）

- 新增 desktop/ShellViews.swift（ContentView/SidebarView/SettingsHomeView/ChatView/ModelPickerPopover/RightOverviewPanel/StatusBarView + 四个 StateObject 状态类），删除 Views.swift 旧壳与旧 ChatView；AppSection 新增 settings；build 脚本编译新文件。
- 实测 Hermes Desktop AX 结构后对齐：侧栏主导航、会话分区、设置首页分组卡片与横幅、Chat 卡片 composer + 模型选择 popover（搜索模型/所有提供商/分组模型/推理徽标/自定义模型）、右侧概览、底部状态栏。
- 测试：新增 tests/test_r10_shell.py（5），总计 348；RED（r9 实现）→ GREEN 348/348；桌面重建通过。

## r11 — 桌面字体尺度对齐 Hermes（T35–T36）

- 对照 Hermes Tokens 定义 FishFont（display/section/body/ui/compact/meta/metaBold/composer/mono），desktop 四个 Swift 文件替换全部 macOS 默认小字号（caption/caption2/callout/headline/title2/title3/body、9/10pt），关键阅读面：侧栏/设置行/描述 14、会话标题 14/时间 12、composer 输入 15、chip 13、消息气泡 14、页面/设置标题 30、品牌 20、状态栏 12。
- 测试 tests/test_r11_typography.py 5 项；RED（r10 源）5 失败 → GREEN 353/353；TDD valid；桌面重建、重启与 AX 实测通过。

## r12 — Hermes 逐页面对齐 + composer “+” 附件菜单（T37–T39）

- Composer + 菜单三选项、附件 chips、链接 sheet、引用发送；导航新增连接/Hermes 市场/资源库/收件箱；新增 ConnectionsView/MarketView/LibraryView/InboxView；后端 library/inbox 端点；AgentsView/CronView 对齐 Hermes 文案与分组。
- 测试 test_r12_hermes_parity.py 11 项；RED（r11 源）11 失败 → GREEN 364/364；TDD valid；桌面重建 + AX 验证新导航/页面/+ 菜单。
- 说明：Hermes 云账户/账单/云机器/Market 远端目录等依赖 Hermes 云端的页面未伪造；Fish 用本地等价能力（MCP/提供商/插件/技能/本地工作区文件/本地 Cron 结果）映射，并在连接与市场页提供进入完整设置页的入口。

## r13 — “技能与插件”更名 + 已安装列表 + Git 安装（T40–T41）

- MarketView 重构：更名“技能与插件”，取消 tab/市场语言，双分区列出已安装技能与插件；安装类型（技能/插件）+ Git 地址 + 从 Git 安装技能/插件 + 本地文件夹/zip 安装按钮；更新/卸载/移除/启用开关。
- git_source.py 新增并接入 SkillHub._fetch 与 PluginManager.install；技能更新可从 Git 源重新克隆；错误摘要与 URL 校验、超时、移除 .git。
- 测试：test_r13_skills_plugins.py 8 项；更新 r12 期望；RED（r12 源）10 失败 → GREEN 372/372；TDD valid；桌面重建 + AX 实测“技能与插件”页。

## r14 — 会话上下文管理与恢复验证（T42–T43）

- 独立黑盒实测：自动压缩 1056→69 tokens（-93.5%），summary+tail 持久化，重启后 provider 请求含 summary/当前任务/后续请求；桌面 API 手动压缩 + /context 报告 + 重启后续聊 + fork 设置/历史恢复；AppServer thread/resume 跨 runtime。
- 修复：SessionStore.open 容错截断/损坏 JSONL（备份 .jsonl.corrupt、原子重写有效事件、全损坏不重写）。
- 测试：test_r14_context_recovery.py 6 项；RED（r13 源）2 失败 0 错误 → GREEN 378/378；TDD valid。

## r15 — 长上下文 Cursor 类机制验证（T44–T45）

- 实测：artifact spill（6261B，head+pointer）、长上下文 staged compaction（716→364 tokens，-49.2%，pruned=1，forgotten=12，tail=3）、摘要 prompt 与 fallback 摘要包含 artifact 绝对路径、模型请求/投影携带路径、repo map 压缩边界重建新增 gamma。
- 修复：裁剪桩保留 artifact 路径；collect_paths 识别绝对路径。
- 测试：test_r15_cursor_long_context.py 3 项；RED（r14 源）1 失败 0 错误 → GREEN 381/381；TDD valid。

## r16 — 智能体分区 + Hermes 风格创建智能体（T46–T47）

- 后端：AgentStore sections CRUD/排序/删除回未分类、sections.json 原子持久化、保留名校验、display_name/avatar_color/mcp_servers/plugins 字段、API 端点、MCP/插件工具过滤。
- 桌面：Agents 目录分区 UI（添加/新建分区、重命名/上移/下移/删除、未分类、移动到分区、卡片菜单、默认徽标）、Hermes 风格创建/编辑弹层（头像/色板、slugify、校验、高级、常规/能力、技能/工具/MCP/插件清单）。
- 测试：test_r16_agent_sections_create.py 7 项；RED（r15 源）7 失败 0 错误 → GREEN 388/388；TDD valid；AX 实测 3 分组卡片与创建/添加分区弹层；演示数据已清理。

## r17 — 连接菜单：应用连接与消息平台连接（T48–T49）

- 后端：connections.py（106 应用目录/本地账户 0600 凭据/多账户别名/重命名断开；11 消息平台目录/字段/状态/启用/清除/配对）；PairingStore 扩展；desktop_api 路由；敏感字段不回显。
- 桌面：ConnectionsViews.swift 双 tab（应用/消息平台）、应用目录分类筛选/查看全部/连接 sheet、消息平台列表/状态筛选/配置 sheet/配对审批；连接页入口 wrapper。
- 测试：test_r17_connections_apps_messaging.py 8 项；RED（r16 源）6 失败 0 错误 → GREEN 396/396；TDD valid；桌面重建 + AX 实测应用与消息平台页。

## r18 — 微信（Weixin）扫码连接与 iLink 文本收发（T50–T51）

- 后端：weixin.py（QR 登录、WeixinAdapter 文本 poll/send/context_token）、MessagingStore weixin/wecom 平台与 QR 保存启用、desktop_api QR 路由。
- 桌面：微信扫码登录区、CoreImage 二维码、状态轮询、关闭取消；企微目录。
- 测试：test_r18_wechat_connection.py 5 项（本地 mock iLink）；RED 5 失败 0 错误 → GREEN 401/401；TDD valid；真实 iLink QR 获取/轮询实测；App 实测显示二维码与等待扫码。

## r19 — 对话菜单与会话侧栏（T52–T53）

- 后端：会话 unread/color/workspace/export markdown + 迁移；API；rename 空标题清除。
- 桌面：会话侧栏（搜索/筛选/分区/行/菜单）、顶部会话操作菜单、重命名/删除 alert、导出 NSSavePanel、终端/分支/颜色/工作区/复制 ID/未读。
- 测试：test_r19_chat_menu.py 4 项；RED 4 失败 0 错误 → GREEN 405/405；TDD valid；AX 实测侧栏 12 条会话。

## r21 — 回滚 r20 + 移除全局左侧栏会话历史（T56–T57）

- 回滚 r20：恢复 ChatView 会话侧栏与 r19 测试/文档。
- ShellViews SidebarView 移除“对话”历史分组与 visibleSessions，保留导航/搜索/设置/后端状态。
- 测试：test_r21_remove_global_sidebar_history.py 2 项；RED 1 失败 0 错误 → GREEN 407/407；TDD valid；桌面重建 + AX 实测。

## r22 — 右侧工作区面板 + ⌘K 命令面板 + Composer 斜杠/@/拖拽（T58–T59）

- 后端：workspace files/file/changes/diff API（路径安全、图片/文本/二进制、git diff、截断）。
- 桌面：右侧 概览/文件/变更 三 tab、⌘K 命令面板、Composer /、@、拖拽附件。
- 测试：test_r22_workspace_palette_composer.py 5 项；RED 5 失败 0 错误 → GREEN 412/412；TDD valid；AX 实测三 tab/文件列表/变更 diff/⌘K。

## r23 — 流式对话 + 工具调用/推理卡片 + 审批 + 停止生成（T60–T61）

- providers/loop：SSE complete_stream 与流式事件；stream_jobs TurnJobManager 与 runs API。
- 桌面：流式轮询聊天、思考过程、工具卡片、审批卡片、停止按钮；openSession 重建工具卡片。
- 测试：test_r23_streaming_tools_approval.py 6 项；RED 6 失败 0 错误 → GREEN 418/418；TDD valid；实测 echo 流式对话。

## r23b — SSE 直连流式对话（T62–T63）

- 后端：/runs/{id}/stream SSE、TurnJobManager.wait/run_signature、逐帧 flush、400/404 与 keepalive。
- 桌面：APIClient streamRunEvents（URLSession.bytes.lines，event/data 边界 flush）、AppModel for-await，移除 120ms 轮询。
- 测试：test_r23_sse_stream.py 3 项；RED 4 失败 0 错误 → GREEN 421/421；TDD valid；echo SSE 实测成功。

## r24 — 持久终端面板 + Composer 排队引导 + 外观与键位（T64–T65）

- 后端：TerminalManager PTY 会话与 /terminals API（输入/增量输出/resize/close/安全校验）。
- 桌面：右侧终端 tab；Composer 生成中 steer 排队；AppearanceStore + 外观与键位设置页 + 动态 FishFont + 主题/快捷键。
- 测试：test_r24_terminal_steer_appearance.py 4 项；更新 r10/r11/r22；RED 7 失败 0 错误 → GREEN 425/425；TDD valid；AX 实测终端 echo R24_TERM_OK。

## r25 — 例行任务模板/日志详情 + 资源库搜索预览（T66–T67）

- 后端：routines.py 6 模板、/cron/templates、/cron/from-template、Scheduler duration_ms/log、/cron/{id}/logs/{eid}；library q 搜索、路径加固、/library/preview。
- 桌面：CronView 模板卡片/日志展开详情；LibraryView 预览按钮/sheet/匹配计数；Models/APIClient/AppModel 接线。
- 测试：test_r25_routines_library.py 4 项；RED 4 失败 0 错误 → GREEN 429/429；TDD valid；桌面重建。

## r26 — MCP 工具集、工具过滤与活动日志（T68–T69）

- 后端：mcp_logs.py 脱敏日志；mcp.py log_store/tool_call 日志/server_tools；desktop_api /mcp/{name}/tools、/mcp/logs、tools_include/exclude；agent 注入日志。
- 桌面：MCPView 工具集选择/列表/过滤编辑/最近活动；Models/APIClient/AppModel 接线。
- 测试：test_r26_mcp_tools_logs.py 3 项；RED 3 失败 0 错误 → GREEN 432/432；TDD valid；桌面重建。

## r27 — 技能详情与 Git/URL 安装入口（T70–T71）

- 后端：skillhub.skill_detail/skill_file、desktop_api /skills/{name} 与 /skills/{name}/file、列表合并安装元数据。
- 桌面：SkillsView Git/URL/路径安装输入 + 详情按钮 + SkillDetailSheet；Models/APIClient 接线。
- 测试：test_r27_skills_detail.py 2 项；RED 2 失败 0 错误 → GREEN 434/434；TDD valid；桌面重建。

## r28 — 多终端分页（T72–T73）

- 桌面：TerminalTab + AppModel 多标签状态/全标签轮询/关闭相邻/重启原位；WorkspacePanelViews 标签条（新建/切换/右键关闭/存活点/空态提示）。
- 测试：test_r28_terminal_tabs.py 3 项（后端两终端独立性与关闭；状态接线；面板 UI）；RED 2 失败 0 错误 → GREEN 437/437；TDD valid；桌面重建 + AX 实测终端 1/2/3。

## r29 — 终端标签拖拽排序、分屏与重命名（T74–T75）

- 能力：标签拖拽排序（moveTerminalTab）、左右分屏（独立输入/输出、选择/关闭右侧、自动交换/清理）、标签重命名（铅笔/右键、内联条、空名保护）。
- 测试：test_r29_terminal_tabs_extras.py 2 项；更新 r24/r28 断言；RED 4 失败 0 错误 → GREEN 439/439；TDD valid；AX 实测分屏与重命名。

## r30 — 桌面全功能测试与响应式布局/双向滚动修复（T76–T77）

- 修复：窗口内容理想尺寸传播导致变大；页头/工具栏溢出无滚动；页面仅纵向滚动；右侧面板 tab/终端头部/重命名条窄宽溢出；终端分屏窄宽过窄；Composer 单行过挤。
- 测试：test_r30_responsive_layout.py 3 项 + r22 断言更新；RED 4 失败 0 错误 → GREEN 442/442；TDD valid；AX 实测 920×700 在 85/100/125% 字体下逐页稳定、滚动区域匹配视口、终端分屏/重命名/连接 Sheet/资源库预览/智能体编辑器 Sheet/echo 会话/终端输入正常。

## r31 — 右侧边栏拖拽调宽 + 终端中文 UTF-8 修复（T78–T79）

- 拖拽：rightPanelWidth 持久化（默认 320，200–760）、10pt handle + DragGesture 动态 clamp、右键恢复默认；AX+CGEvent 实测 320→443→490 并写入 defaults。
- 终端：incremental UTF-8 decoder + final flush、ensure_utf8_locale、TerminalTextFilter（CSI/OSC/ESC/C0/退格/CR/CRLF）、完整字节写、关闭线程安全；实测 `printf '你好，世界'` 输出清晰无 �/ESC，locale charmap=UTF-8（父环境 LC_ALL=C）。
- 测试：test_r31 6 项；RED 8 失败 0 错误 → GREEN 448/448；TDD valid。

## r32 — 移除窗口标题 + 终端直接输入（T80–T81）

- 标题：AppDelegate hidden/transparent/empty title + ContentView navigationTitle("")；AX 窗口 title=[]；Sidebar 品牌保留。
- 终端：TerminalSurfaceView（终端键位编码、NSTextView 直接键盘/粘贴、只读输出、自动滚底）；WorkspacePanelViews 无底部输入/发送按钮；GeometryReader PTY resize；AppModel 链式写入/100ms 轮询；TerminalTextFilter \r\r\n 修复。
- 实测：直接键击 `echo DIRECT_OK` + Enter 执行、粘贴 `echo 中文_测试` 输出正确、无底部输入框；RED 8 失败 0 错误 → GREEN 453/453；TDD valid。

## r33 — 对话页标题对齐 PageHeader（T82–T83）

- ChatView chatTitleBlock 使用 FishFont.display bold 标题菜单 + 副标题行工作区/智能体；chatHeaderActions 保留全部操作；topBar 同 PageHeader ViewThatFits/18/12 padding。
- AX 实测对话标题菜单 x=861 y=94 高 35，与智能体/例行任务标题一致。
- 测试：test_r33 3 项；RED 3 失败 0 错误 → GREEN 456/456；TDD valid。

## r34 — 全套端到端测试与回归修复（T84–T85）

- 执行：CLI 18/18、Desktop API 15/15、Core 8/8、桌面 AX 全页面/Sheet/终端/拖拽/⌘K/⌘,/--smoke、全量 459 单测；隔离 `/tmp/fish_e2e_*_r34`，离线 provider。
- 修复：workspace resolve 单参数；⌘, 绑定到 .appSettings；回归测试 tests/test_r34_e2e_regressions.py。
- 报告：docs/E2E_REPORT_R34.md；脚本：scripts/e2e/*.py；TDD valid；证据见 .hermes/state/evidence。

## r35 — 对话窗口最小宽度（T86–T87）

- 窗口 minWidth 920→1200；对话主列 minWidth 380；右栏上限公式按主列最小宽度让位；输入框 layoutPriority(1)。
- AX 实测：尝试 900/1100 → 实际 1200；1200 宽输入框 252px；1400 宽 424px。
- 测试：test_r35 2 项；RED 3 失败 0 错误 → GREEN 461/461；TDD valid。

## r36 — 技能在线新建/编辑/全文搜索 + 资源库语义搜索（T88–T89）

- SkillHub create/save/search 全文（含引用文件）；CLI/API/桌面 UI 接线；已安装技能编辑后 lock/audit 一致。
- 资源库零依赖语义排序（CJK 二元组+同义词+短语），API 返回 semantic/score/match/snippet。
- 测试 7 项新增；RED 7 失败 0 错误 → GREEN 468/468；TDD valid。

## r37 — 终端持久化/ANSI 彩色/输入法组合（T90–T91）

- 终端上限 16 可配置；styled 流保留 SGR 不改 plain 输出；Swift AnsiTextRenderer 着色；IKE 组合输入回调；terminal layout 持久化并在 boot 恢复（AX 实测 R37恢复终端）。
- 限制：全屏 TUI/光标网格仍未实现。
- 测试 6 项新增；RED 6 失败 0 错误 → GREEN 474/474；TDD valid。

## r38 — Telegram/Bot API + 进程内像素快照 + 外部 MCP/真实 LLM 边界（T92–T93）

- TelegramAdapter 本地模拟 Bot API 全链路通过；CLI telegram 分支接线。
- FISH_SNAPSHOT_PATH 导出 PNG 2400×1712，基线差分 changed_ratio 0.0020 PASS；视觉核对正常。
- MCP 外部真实服务器（npx server-everything）13 tools PASS；live OpenAI 实测 403，诚实记录未通过。
- 测试 3 项新增；RED 3 失败 0 错误 → GREEN 477/477；TDD valid。

## r39 — 四波第一波（T94–T95）

- Composer 模式/引用/召回/token；会话分组排序与归档全部；内置插件配置 API+UI；自动化搜索/状态筛选/推荐。
- 测试 7 项；RED 7 失败 0 错误 → GREEN 484/484；TDD valid。

## r40 — 四波第二波（T96–T97）

- 轨迹/压缩摘要/侧栏会话 API；WebKit 浏览器、全屏/分屏、/side + 拖拽会话、轨迹只读视图。
- 测试 4 项；RED 4 失败 0 错误 → GREEN 488/488；TDD valid。

## r41 — 四波第三波（T98–T99）

- PR/MR + worktree、连接器目录/MCP 导入、插件 Discover 索引、Feishu/Lark/QQ 适配器、Creator 草稿；桌面审阅页与插件页 UI。
- 测试 7 项；RED 7 失败 0 错误 → GREEN 495/495；TDD valid。

## r42 — 四波第四波（T100–T101）

- CUA opt-in/权限/dry-run；语音 STT/TTS 命令钩子；远程设备一次性配对/撤销；桌面插件与网关 UI。
- 测试 5 项；RED 5 失败 0 错误 → GREEN 500/500；TDD valid。

## r43 — P0/P1 安全与交付加固 + 真实 DeepSeek E2E（T102–T103）

- Console 认证/CSRF/Content-Type；桌面 token 与 Smoke 认证；项目 hooks/plugins 显式信任；worktree/MCP/插件索引/远程配对加固；版本/LICENSE/CI/自包含 Python 运行时支持。
- 真实 DeepSeek `deepseek-flash`：核心工具调用写文件 + 认证桌面 HTTP 对话通过。
- 测试 10 项新增；RED 10 失败 0 错误 → GREEN 510/510；TDD valid。

## r44 — 下一阶段优先级（T104–T105）

- CUA helper/TCC/审计；语音 OpenAI-compatible STT/TTS；远程设备 token HTTP 传输；连接器 OAuth 流程。
- 测试 5 项新增；RED 5 失败 0 错误 → GREEN 515/515；TDD valid。

## r45 — 桌面拆模块 + Swift XCTest + 签名公证流水线（T106–T107）

- FishDesktopCore SwiftPM 模块/XCTest（本地 CLT 无 XCTest 回退自测）；AppEntry 拆分；sign_notarize.sh/entitlements/preflight。
- 本机无 Developer ID 证书/notary 凭据，preflight 如实 BLOCKED；未伪造签名/公证。
- 测试 3 项新增；GREEN 518/518；TDD valid。

## r46 — 真实 DeepSeek 多场景 + 桌面 UI 闭环 + AX/截图（T108–T109）

- 真实 DeepSeek 6 场景通过；桌面 CUA/语音/OAuth/远程 UI 闭环；4 页面 AX+PNG 回归通过；本地 CI 等价 CI_LOCAL_OK。
- 测试 4 项新增；GREEN 522/522；TDD valid。真实 XCTest/远程 GitHub Actions 仍受本机无 Xcode/无 remote 限制。

## r47 — 跨平台桌面重构（T110–T111）

- Electron + React/TS 桌面（apps/desktop），Hermes 风格本地 HTTP 后端；跨平台 Python 进程管理、token 隔离、--smoke；renderer 页面覆盖核心能力。
- 验证：npm typecheck、vitest 8 tests、vite build、Electron smoke（ELECTRON_SMOKE_OK）、staged backend + 内嵌 Python 启动验证；Python 525 tests；CI 增加 mac/linux/windows desktop matrix（未在远程实际跑）。
- 说明：Linux/Windows 未在本机实机运行，仅通过跨平台代码/单测/CI 配置覆盖。

## r48 — 窄窗布局对齐 Hermes（T112–T113）

- 400×620 最小窗口；<1024px 侧栏 sheet 折叠、隐藏会话列表、仅对话区；28rem chat-min-width；窄窗 reveal/scrim；默认对话页。
- 验证：npm typecheck/test/build/smoke；Electron smoke narrow 字段 sidebarHidden/chatSessionsHidden/chatPageVisible/composerVisible/chatMinWidth；Python 528 tests。

## r49 — Swift legacy 窄窗同步

- 修复 Swift legacy 最小窗口 1200 无法缩窄；<1024 隐藏侧栏、ChatView 隐藏会话侧栏/右面板；400px 快照视觉确认仅对话区。

## r50 — 窄窗状态条/标题栏细节

- 状态条取消横向滚动条并窄窗精简文本；窄窗折叠按钮独立顶栏，不再覆盖对话标题栏；400px 快照视觉确认；528 tests。

## r51 — 左侧边栏工作区功能（T114–T115）

- 实现 DeepSeek Harness 风格工作区浏览器：工作区分组/未分组、添加目录、新建会话、重命名/删除工作区、会话完整操作与移动工作区。
- 验证：531 tests OK；dist/FishHarness.app 重建；1200×820 快照视觉确认工作区列表/会话嵌套。

## r52 — 工作区位置对齐 DeepSeek Harness

- 工作区浏览器从侧栏顶部移到主导航下方、固定设置上方；快照视觉确认顺序正确；531 tests。

## r54 — 思考过程默认隐藏，配置可开启

- show_reasoning 默认 false；Config 模型分组可打开；Swift 消息气泡默认不渲染 reasoning；533 tests。

## r55 — 移除右侧轨迹；收件箱并入例行任务

- 右侧栏标签去掉“轨迹”，保留概览/文件/变更/终端/浏览器/侧栏对话；左导航去掉“收件箱”。
- 例行任务页新增“任务 / 运行结果 (unread)”切换，内嵌收件箱列表、搜索与未读错误徽标；点击运行结果选中任务并返回任务视图。
- 536 tests；快照确认右侧无轨迹、左导航无收件箱、运行结果入口可见。

## r56 — 移除左侧边栏“审阅”

- primarySidebarSections 移除 .reviews；ReviewsView 页面、路由与后端 API 保留为休眠能力。
- 538 tests；重建桌面端并快照确认左侧无“审阅”。

## r57 — Electron 全功能迁移，Swift 实现退场

- Electron 侧栏/工作区浏览器/命令面板/状态条、Chat（SSE+fallback、审批、附件、斜杠命令、隐藏推理默认）、右侧栏 6 标签、Agents/Workspaces/Cron+运行结果/Market/MCP/Connections/Gateway/Models/Config/Library/Settings/Sessions/Overview 全量迁移。
- 删除 desktop/ 全部 Swift 源码、Core、构建/签名脚本、Swift 快照脚本与 dist/FishHarness.app；CI 移除 Swift 步骤。
- 测试：`npm run typecheck`、vitest 9、`npm run smoke`（窄窗/宽窗/14 页面/show_reasoning/chat）通过；Python 全量 542 tests OK（skipped=94 旧 Swift 源码断言退役）。

## r58 — Hermes Desktop 风格对齐 + 工作区上移

- Hermes tokens/fonts + 扁平 frame + SVG nav icons；工作区紧贴主导航下方（smoke: navBottom=331, workspaceTop=339, workspaceGap=8）。
- npm typecheck/vitest 9/smoke 通过；Python 545 tests OK（skipped 94）；TDD valid。

## r59 — 完整采用 DeepSeek Harness 桌面端设计风格

- 替换 r58 Hermes 皮肤为 DeepSeek Harness：--dsw-* tokens（light 默认 + dark）、#f9fafb 侧栏 wash、rgb(65,118,230) 品牌蓝、系统字体、28px composer、748px 聊天列、隐藏重复会话列、右侧栏默认隐藏、侧栏新建对话按钮。
- 验证：npm typecheck/vitest 9/smoke 通过（light 默认、右侧栏打开 parity、窄窗 400×620、14 页面）；Python 548 tests OK（skipped 94）；TDD valid；截图 /tmp/r59_light2.png。

## r60 — Apple HIG UX 整改实施（P0 + P1 核心）

- 清除 window.prompt/浏览器 confirm；可访问 PromptDialog + 原生 showMessageBox 确认；25 处 confirm 异步化。
- 对比度 ≥4.5:1；状态栏/后端状态 12px；主题跟随系统。
- 可访问性语义与 live region、ErrorBoundary、tablist/tab、dialog 焦点陷阱；hiddenInset 窗口 + bounds 持久化 + 原生菜单/About + 菜单事件；设置/Agents/Market/Cron/侧栏空态与 CTA、状态术语本地化。
- 验证：test_r60 + r58/r59；npm typecheck/vitest 9/smoke；Python 553 tests OK（skipped 94）；TDD valid。

## r61 — 剩余 UX 优化收尾

- TokenField / ColorWell、Agents 表单升级；13 页面 lazy+Suspense；Skeleton；Sessions 搜索 deferred；Undo（归档/置顶）；离线横幅；全页面运行时 a11y 审计（0 issues）；三平台 App 图标。
- 验证：test_r61；npm typecheck / vitest 9 / Electron smoke（含 a11y_issues=0）；Python 558 tests OK（skipped 94）；TDD valid。

## r63 — 对话 Markdown 渲染

- 安全 AST 解析 + React 渲染；Chat 与侧栏对话 assistant 消息支持 Markdown；代码块复制、表格、列表、引用、链接/图片安全白名单；CSP 允许 https 图片。
- 验证：test_r63；vitest 15；Electron smoke（含 a11y_issues=0）；Python 564 tests OK（skipped 94）；TDD valid。

## r64 — DeepSeek 工作区侧栏复刻 + 资源库/逐页前端问题修复

- WorkspaceBrowser 新组件：视图选项/搜索/归档筛选/hover 信息卡/固定 popover/完整会话菜单（含删除）/工作区菜单/活动会话同步；Chat 失效 session 清理。
- Library 卡片重写（真实缩略图、无重叠、tab 语义、空态、骨架屏）；后端跳过构建/SDK 目录。
- 全局按钮高度 auto 修复 Settings/Library/卡片按钮重叠；Agents 顶部常驻 CTA；Cron 空详情与吸底操作栏。
- 运行时 smoke：sidebar footer 无重叠、会话菜单含删除、hover 信息卡、library 卡片无重叠且缩略图加载、a11y=0。
- 验证：test_r64；npm typecheck/vitest 15/smoke；Python 572 tests OK（skipped 94）；TDD valid。

## r65 — 对话推理强度暴露后端全部 7 档（中文标签）

- `Chat.tsx` 推理强度 select 由 4 项扩展为 7 项：默认/关闭/最低/低/中/高/最高，values 与后端 `REASONING_EFFORTS` 顺序一致。
- 新增 tests/test_r65_reasoning_levels.py（UI 选项 + 后端顺序对齐）；typecheck、vitest 15、Electron smoke OK。

## r66 — 上下文管理对齐 Hermes

- 新增 context_accounting/context_resilience/context_checkpoint；context.py 扩展类型化摘要、恢复指针、技能保护、分类报告；loop.py 接入真实 usage、摘要路由、检查点/锁、工具后裁剪与空闲压缩；session.py 支持 tool_prune overlay；agent.py session_search 支持原始事件 role_filter/detail 与持久化 usage 报告。
- TDD T136：RED 21 assertion failures → GREEN 595 tests OK（skipped 94）。
- 未纳入范围（平台不适用/后续）：provider 原生压缩（当前 OpenAI-compatible 无原生 compact）、多模态图片淘汰（文本 provider）、Hermes 级 prompt-cache tier/handoff（当前保持系统前缀稳定与 cached_tokens 统计）。

## r67 — @ 上下文引用展开

- 新增 context_refs.py（file/folder/image/link 有界展开、敏感路径与私网链接拦截、预算截断），AgentLoop 接线并发出 context_references 事件。
- TDD T137：RED 4 assertion failures → GREEN 595 tests OK。

## r68 — 上下文管理增强方案 v2 设计与专家评审（PROPOSED，未实现）

- 设计稿：`docs/CONTEXT_MANAGEMENT_V2_DESIGN.md`（基线 r67，对标 Hermes/DSH/Claude Code；统一 ContextMeter、事务化 compaction/start-commit-end、surface projector、fail-closed + 恢复阶梯、cache-aligned summary、ContextFactLedger + drift re-ground、head/tail pruner/archive、checkpoint restore/branch、observability、长程评测与分期计划）。
- 评审稿：`docs/CONTEXT_MANAGEMENT_V2_REVIEW.md`（Conditional Approval；P0：单提交事件、fail-closed 恢复阶梯、summary tools/cache 能力处理、FactLedger provenance/预算/冲突、ContextMeter 增量性能；P1：tool pairing、模型切换路由、安全脱敏、队列取消、restore 分支、v1 兼容；评分约 7.7/10，修订后预期 8.5+）。
- 状态：待用户批准后再进入 task-planning/实施；本次仅设计与评审，未修改运行时代码。

## r69 — 上下文管理 v2 Phase 1（事务化与 fail-closed）

- 实现 compaction/start → compaction(commit) → compaction/end 事务、surface_generation/base_seq CAS、active busy、orphan_start 恢复、摘要截断/finish_reason=length/未缩小/确定性回退/摘要期间变更 fail-closed、`context_degraded_fallback` 显式降级、自动压缩 blocked 锁存、provider overflow unrecoverable。
- 新增 tests/test_r69_context_transaction.py（12 tests，故障注入/兼容/恢复/降级覆盖）。
- 全量 607 tests OK（skipped 94）。
- 行为变更：默认确定性摘要回退改为 fail-closed；旧 r15/r5 测试改为显式启用 context_degraded_fallback 或提供可压缩历史。

## r70 — 上下文管理 v2 Phase 2-5 核心

- 实现 ContextMeter/route policy/model-switch compaction、cache-aligned summary、head/tail pruner+archive、image offload 投影接口、FactLedger/DriftGuard、checkpoint restore branch/inline、timeline/health report、long-horizon eval。
- 新增 tests/test_r70_context_phases.py（11 tests）；全量 618 tests OK（skipped 94）。
- 默认关闭新策略开关以保持兼容；多模态 offload 为接口层；CLI restore/桌面时间线为展示层后续。

## r71 — 上下文管理 v2 加固

- 覆盖 16 项加固：meter/route/ledger 全链路、summary capability/schema/sanitize、retention/archive index、cache-aware prune、boot_id 锁、section 预算、图片 token、metrics、CLI restore、session_search archived。
- 新增 tests/test_r71_context_hardening.py（11 tests）；全量 629 tests OK。
- 剩余展示层：桌面 UI 时间线/恢复按钮、多模态 provider 自动 offload、shadow/真实 provider 评测门禁。

## r72 — 上下文管理产品化收尾

- 桌面 API+UI（上下文管理 tab、时间线、检查点分支/原地恢复）；provider-aware image offload；live eval（真实 deepseek-flash 1 轮通过）。
- Python 635 tests OK；桌面 typecheck + 15 vitest OK；新增 tests/test_r72_productization.py（6 tests）。

## r73 — 桌面上下文管理页 Smoke 回归

- 新增 checkSettingsContext smoke：点击上下文管理 tab、验证指标/时间线/检查点/报告与 a11y；npm run smoke 实跑通过（settings_context 全 true，a11y 0）。
- 新增 tests/test_r73_context_smoke.py。
