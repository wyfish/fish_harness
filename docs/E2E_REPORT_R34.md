# Fish Harness 端到端测试报告（r34）

- 日期：2026-12-19
- 版本：0.2.0
- 测试环境：macOS 27.2.1 / Python 3.11.15 / 原生 SwiftUI App `dist/FishHarness.app`
- 隔离策略：所有 E2E 使用 `/tmp/fish_e2e_*_r34` 临时 HOME/CWD，不触碰真实 `~/.fish_harness` 用户数据；外部模型统一使用离线 `echo` / `MockProvider`，不访问真实网络。

## 1. 汇总

| 层级 | 脚本 / 方式 | 结果 |
|---|---|---|
| CLI / 平台命令 | `python3.11 -B scripts/e2e/cli_e2e.py` | **18/18 PASS** |
| Desktop HTTP API / SSE / 终端 | `python3.11 -B scripts/e2e/api_e2e.py` | **15/15 PASS** |
| 核心运行时（工具/权限/审批/压缩/子代理/MCP） | `python3.11 -B scripts/e2e/core_e2e.py` | **8/8 PASS** |
| 原生桌面 App AX 交互 | 临时 seeded home + System Events / CGEvent | 页面、Sheet、聊天、终端、拖拽、快捷键全部通过（见 §5） |
| 桌面 `--smoke` | `FishHarness --smoke` | `SMOKE_OK`（echo chat + session） |
| 单元/集成回归 | `python3.11 -B -m unittest discover -s tests` | **459/459 PASS** |
| TDD 约束 | `lane_contract_validator.tdd_valid(.hermes/state, "full")` | `True` |

## 2. CLI / 平台命令（18/18）

脚本：`scripts/e2e/cli_e2e.py`

- doctor / init / config show-get-set-unset-path-init
- run（echo）/ exec JSONL 事件流 / repl（/help、对话、/quit）
- app-server JSON-RPC（initialize、thread/start、submit、wait、sessions/list、shutdown）
- sessions new/list/show/rename/pin/unpin/archive/unarchive/fork/search/stats/delete
- provider add/list/remove（key 只存 `key_env`，不落明文）；model set/show/list
- profile list/create/use/current/show/delete
- workspace add/list/show/use/current/folder-add/folder-rm/resolve/remove
- agent create/list/show/update/use/current/clear-active/rm
- skills install/list/view/search/audit（篡改检测）/uninstall + taps add/list/tap-install
- plugins install/list/show/enable/disable/loaded/remove
- mcp add/list/test/disable/enable/rm（真实 stdio MCP fixture 握手）
- cron add/list/show/run/logs/pause/resume/rm（脚本任务真实执行）
- gateway status/adapters/routes + filequeue 收件箱→配对码→pair-approve→回复 outbox
- catalog / map / context / learn --dry-run / learning list

## 3. Desktop HTTP API（15/15）

脚本：`scripts/e2e/api_e2e.py`（启动真实 `fish desktop-backend --port 0` 进程）

- overview / doctor
- chat 创建会话并续聊、会话 detail events、search、rename、pin、archive/unarchive、fork、export、delete
- `/sessions/{id}/chat/stream` 增量事件（assistant_delta 汇聚 = 最终文本）+ 原始 SSE（`event: update` / `event: done`）+ 错误 400/404
- agents sections 增删改排序、agent CRUD/current、agent+workspace 绑定聊天
- workspaces CRUD/folder/resolve/current/delete
- cron templates（≥5 模板）、from-template、脚本运行、logs 详情（duration/exit_code）、pause/resume、失败任务 → inbox unread error
- skills install/detail/file 预览/路径守卫/audit/update/uninstall + tap add/search/install/remove
- plugins install/list/show/disable/enable/delete
- MCP add/test（tools=echo）/logs/disable/enable/delete
- models/providers CRUD + 409 保护 + key_env 不回显、config set/unset、profiles create/use 实时切换 home
- connections apps catalog/connect（secret 不回显）/rename/disconnect/local 应用、messaging 保存/清空/校验/配对 approve/revoke
- library 搜索/文本与图片预览/路径越界守卫；workspace files/file/binary 守卫；git changes/diff（修改+未跟踪）
- terminals create/input（raw `\r` 执行 + 中文输出）/resize/list/close/404
- Web 控制台首页 HTML 200

## 4. 核心运行时（8/8）

脚本：`scripts/e2e/core_e2e.py`

- 工具真实往返：write_file → edit_file → apply_patch → shell → read_file → glob → grep；会话日志持久化
- 越界写入拒绝（`../escape.txt`）且文件未创建
- read-only 模式拒绝 write_file
- 审批流：shell `rm -rf` 触发审批；拒绝不执行、允许后执行
- 上下文压缩：staged 引擎生成 compaction 事件（forgotten_seqs / engine）
- 子代理：sync scout 角色过滤写工具、worker 可写、spawn ledger、async background 结果
- 真实 MCP stdio 工具调用（`mcp__fake__echo`）
- 技能安装 + context_report（context_window / sections）

## 5. 原生桌面 App（AX / 截图不可用，坐标与 AX 树实测）

临时 seeded home：workspace `desktop-ws`、agent `desktop-agent`、skill `desktop-e2e-skill`、plugin `desktop-e2e-plugin`、失败/成功 cron 任务各 1、CLI 会话 1。

- 窗口：`title=[]`（顶部 Fish Harness 标题已隐藏）；左侧品牌 `Fish Harness / Agent` 保留
- 页面（⌘1–9 与侧栏 help 点击）：对话、概览、会话、智能体、工作区、例行任务、技能、插件、MCP、技能与插件、连接、资源库、收件箱、设置；窗口尺寸稳定 1201×987
- 设置：侧栏“设置”进入设置首页；点击卡片进入 模型与提供商 / 配置 / 外观与键位（文本与控件均渲染）
- 对话：Composer 输入 `desktop ui chat e2e` 回车 → 出现用户消息与 `echo: desktop ui chat e2e`
- 右侧终端：点击终端标签，AXTextArea 直接键入 `echo E2EOK` 回车 → 输出 `E2EOK`（无底部输入框）；无 ANSI/替换字符
- 右侧边栏拖拽：handle help `左右拖拽调整右侧边栏宽度`，CGEvent 拖动后 `defaults` 宽度 320 → 357
- Sheet：技能详情（desktop-e2e-skill / SKILL.md）、资源库预览（notes.md）、连接 Gmail Sheet 打开/关闭正常
- 命令面板 ⌘K 打开（“输入搜索 · Enter 执行 · Esc 关闭”）
- 设置快捷键：⌘,（key code 43 + command）打开设置页
- `--smoke`：`SMOKE_OK {"chat":"echo: smoke","ok":true,...}`

## 6. E2E 发现并修复

1. **CLI `workspace resolve <path>` 单参数无法解析**（`--` 位置参数被当成 name，实际解析 `"."`）：修复 `cmd_workspace` 使用 `arg or name or "."`；新增回归测试（单位置参数 / 兼容两位置参数 / 未知路径返回 1+none）。
2. **⌘, 设置快捷键绑定规范化**：从“前往”菜单移到 `CommandGroup(replacing: .appSettings)` 的 `设置…` 命令，避免与系统默认 Settings 键位冲突；AX 用 key code 43 实测打开设置页；新增源码回归测试。

## 7. 未覆盖 / 已知边界

- 真实外部 LLM/OpenAI 兼容网络调用未在 E2E 中发起（保持离线确定性）；已有单测覆盖 OpenAI SSE/工具调用解析。
- OAuth/第三方登录弹窗、微信扫码登录后的真实消息收发、Telegram 等真实平台网络未做真实账号 E2E（无凭据/需用户扫码）。
- 桌面视觉像素级截图对比未做（环境无屏幕录制权限）；桌面验证基于 AX 树、坐标、窗口尺寸与 defaults 回读。
- 终端仍为清洗后的纯文本交互（无 ANSI 彩色/光标定位、全屏 TUI、输入法逐字组合）。
- 终端标签、分屏不跨应用重启持久化；后端终端上限 8。
- 任务模板仅内置；技能不能在线编辑/新建/全文搜索；资源库无语义搜索；MCP 无真实外部服务器 E2E；消息平台除微信（未扫码）外仅配置/状态。
- 测试脚本仅用于本地隔离环境，默认使用 `/tmp/fish_e2e_*_r34`，会清理自身临时目录。

---

## 8. r36–r38 边界闭环更新（2026-12-19）

原 §7“未覆盖 / 已知边界”逐项推进结果：

| 边界 | 状态 | 证据 |
|---|---|---|
| 真实外部 LLM/OpenAI 兼容网络请求 | 部分：协议路径已覆盖；真实外网实测 403 | 本地 HTTP/SSE/tool 单测（test_r23_streaming_tools_approval / test_r8_chat_model）；`scripts/e2e/live_openai_e2e.py` 以 `AZURE_OPENAI_API_KEY` 请求 `https://api-cn.omnimaas.cn/v1`（model gpt-5.6-luna）返回 `HTTPError: HTTP Error 403: Forbidden`，需要有效凭据/模型/端点，未伪造 PASS |
| Telegram 真实平台网络 | 适配器与 Bot API 协议 E2E 已实现；真实 bot 账号待 token | `TelegramAdapter`（getUpdates/sendMessage）+ 本地模拟 Bot API 全链路（入站→runner→出站/路由/ledger）通过；无真实 `TELEGRAM_BOT_TOKEN`，未做真实账号 E2E |
| OAuth 登录弹窗 | 未实现真实 OAuth 弹窗流程 | 无第三方 OAuth client id/secret；连接页仍为配置/状态；需真实凭据后补 OAuth loopback |
| 微信扫码真实消息收发 | 未做（需用户扫码） | iLink QR 流程已有；等待用户微信扫码确认 |
| 像素级截图对比 | 已实现（进程内快照，无需录屏） | `FISH_SNAPSHOT_PATH` 导出 PNG 2400×1712；`docs/e2e_baseline/desktop_chat.png`；`scripts/e2e/desktop_snapshot_e2e.py` 与 `png_diff.swift` 对比 changed_ratio≈0.0020 通过；已人工视觉核对布局/输入框/双侧栏/右侧栏渲染正常 |
| 终端 ANSI 彩色 | 已实现 | SGR 16/256/真彩色/加粗/斜体/下划线/背景，独立 styled 流 + Swift AnsiTextRenderer；单测通过 |
| 终端光标定位/全屏 TUI | 未完整实现 | 仍清洗光标控制；仅支持行编辑/CR/退格与颜色；全屏网格/alternate screen 尚未实现 |
| 终端输入法逐字组合 | 已接入 | TerminalKeyTextView NSTextInputClient 回调（interpretKeyEvents/insertText/setMarkedText/markedRange/firstRect）；特殊键仍 raw 字节 |
| 终端标签/分屏持久化 | 已实现 | `fish.layout.terminalLayout` 保存/启动恢复；AX 实测恢复 `R37恢复终端` |
| 终端上限 8 | 已放宽且可配 | 默认 16，`FISH_TERMINAL_MAX_SESSIONS` 1–64；超限测试通过 |
| 技能在线新建/编辑/全文搜索 | 已实现 | SkillHub create/save/search 全文 + CLI/API/桌面新建与编辑保存；7 项测试通过 |
| 资源库语义搜索 | 已实现（本地零依赖） | `GET /library?q=` semantic=true + score/snippet；部署说明/英文同义词测试通过 |
| MCP 真实外部服务器 E2E | 已实现 | `npx @modelcontextprotocol/server-everything` 真实 stdio 服务器：add/test 成功，13 个工具（echo/get-sum 等） |

仍为真实外部条件缺失（非代码可伪造）：有效外部 LLM 凭据/端点、OAuth 客户端凭据、Telegram bot token、用户微信扫码；终端全屏 TUI 为产品功能边界。
