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
- 新增 4 个回归用例（`tests/test_fixes.py::ShellGlobFixTests`），测试总数 150。
- 文档同步：README/DESIGN 管线顺序、硬守卫说明、`Add File` 语义、测试计数。

## 最终验收（第三轮，绑定最终候选指纹）

最终评审由 reviewer-1（派生复核）与 reviewer-2（证据审计 + 验收/质量判定）在最终候选指纹上执行，结论与逐条 AC 证据保存在 `.hermes/state/reviews/reviewer-1.json`、`reviewer-2.json`、`acceptance.json`、`quality.json`；最终门禁结果在 `.hermes/state/gate-results.json`。

### 已知残余风险（非阻塞，接受为后续工作）

1. macOS Seatbelt 读操作放行（写与网络受限）；非 macOS 无 OS 沙箱，仅策略门并在工具输出中提示；shell 敏感路径守卫为策略层（已覆盖 glob/变量展开）而非内核级。
2. MCP 服务器子进程继承完整环境且无 OS 沙箱；启动失败会在运行时初始化阶段抛出。
3. 压缩 `keep_recent=0`（全历史摘要，日志保留原文可追溯）、token 估算粗粒度；摘要质量依赖 provider。
