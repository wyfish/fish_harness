# Design Spec — fish_harness 平台（full lane）

- revision: r1
- authority_source: 用户请求（2026-12-18，"实现一套和 Hermes, CodeX, ClaudeCode, DeepSeek Harness 完整等价的 Harness 工具平台…完整借鉴优点…给出完整详细的设计方案。并独立评审…代码放到 ~/fish_harness"）
- approval_state: approved（用户显式授权设计 + 实现 + 独立评审 + 代码落地）
- status: current

## Objective

在 `~/fish_harness` 交付一个 Python、零第三方运行时依赖的 agent harness 平台 `fish_harness`（CLI `fish`），架构上吸收 Hermes / Codex CLI / Claude Code / DeepSeek Harness 的核心机制，并附带四家架构研究报告、详细设计方案、可运行代码、自动化测试与独立评审记录。

## Non-goals

- 不做 GUI/TUI 富界面、不做多平台 IM 网关适配器。
- 不做远程/分布式执行、不做 Linux/Windows 沙箱实现（非 macOS 显式降级为策略门 + 提示）。
- 不交付真实商业模型凭据；默认离线 `mock` provider，可切换 OpenAI 兼容 HTTP provider。

## Recommended approach

分层：`kernel`（服务/事件/可逆插件注册 + profile/bundle 配置）→ `session`（仅追加 JSONL 事件日志 + 投影/fork/resume）→ `thread`（Op/Event 双队列，UI 无关）→ `loop`（turn/step，条件驱动，steering、compaction、hooks、stop）→ 能力插件（prompt / providers / tools 管线 / permissions+sandbox / hooks / skills / memory / subagents / compaction / mcp）→ 前端（CLI one-shot、exec JSONL、REPL、JSON-RPC app-server）。设计细节见 `docs/DESIGN.md`，四家研究见 `docs/RESEARCH.md`。

## Constraints

- Python ≥3.10（本机用 `python3.11`），仅标准库。
- 默认无网络：测试通过 `mock` provider 与本地假 MCP 服务器离线执行。
- 安全默认 fail-closed：未批准的高风险动作被拒绝而非放行。

## Acceptance Criteria

| ID | 可观察结果 | source_ref |
|---|---|---|
| AC-1 | 插件内核：服务/事件监听/可逆 effect 注册；waterfall 中间件可改写或短路；dispose 后注册全部回滚；profile/bundle 配置分层合并生效。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#4 |
| AC-2 | 会话与协议：仅追加 JSONL 日志为唯一真相；resume 重建消息；fork 生成带 parent 的独立会话；Thread `submit(Op)`/`next_event()` 解耦；CLI、exec JSONL、JSON-RPC app-server 共用同一事件流。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#4 |
| AC-3 | 循环与工具：条件驱动 turn/step；mock provider 驱动多步 tool call；工具经 pre-execute→execute→post-execute 管线；`apply_patch` 支持锚点+模糊匹配；输出截断与密钥脱敏。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#4 |
| AC-4 | 安全：三档权限模式 + 规则 DSL（deny>ask>allow）+ 路径越界/敏感路径阻断 + 审批回调 + macOS Seatbelt profile 生成 + Guardian fail-closed。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#3 |
| AC-5 | 扩展能力：hooks 可 block；skills 渐进披露+skill_manage；memory 硬预算+冻结快照；compaction 剪枝+摘要并写 compact_boundary；subagents 隔离/工具过滤/深度限制/后台回注；MCP stdio 客户端可发现并调用假服务器工具。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#1,#3,#4 |
| AC-6 | 交付验证：unittest 全绿；RESEARCH/DESIGN/REVIEW/README 与实现一致；两名独立评审者（第二名审计第一名证据）+ 验收/质量判定 + final verification。 | 用户请求「完整详细设计方案并独立评审」 |

## Verification notes

- 测试命令：`cd /Users/yuwang/fish_harness && python3.11 -m unittest discover -s tests -v`
- 运行演示：`python3.11 -m fish_harness.cli run "..." --provider mock`
- 独立评审证据：`.hermes/state/reviews/`，最终验证使用 `gate_enforcer.py --outputs`。
