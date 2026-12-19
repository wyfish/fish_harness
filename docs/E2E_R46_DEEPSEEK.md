# Fish Harness 真实 DeepSeek 多场景 E2E 报告（r46）

- 日期：2026-12-19
- 模型：`deepseek-flash`
- Base URL：`https://api.deepseek.com/v1`
- 脚本：`scripts/e2e/deepseek_scenarios_e2e.py`
- 总耗时：38.49 秒
- 结论：`ok = True`（全部 6 个场景通过）

## 结果摘要

| 场景 | 结果 | 关键证据 |
|---|---|---|
| 流式 SSE | PASS | reply=`DEEPSEEK_STREAM_OK`；event: update 帧数=44；事件含 reasoning_delta/assistant_delta/assistant_message/turn_completed |
| 工具审批（允许） | PASS | 捕获 pending_approvals=[{"request_id": "a59d973059", "tool": "shell", "arguments": {"command": "echo DEEPSEEK_APPROVAL_OK"}, "reason": "rule ask: shell:*"}]；允许后 tool_result 含 `DEEPSEEK_APPROVAL_OK`；reply=`DEEPSEEK_APPROVAL_DONE` |
| 工具审批（拒绝） | PASS | 捕获 pending_approvals=[{"request_id": "972c032db8", "tool": "shell", "arguments": {"command": "echo DEEPSEEK_CANCEL"}, "reason": "rule ask: shell:*"}]；拒绝后 tool_result `is_error=true`；status=completed |
| 上下文压缩 | PASS | engine=`staged`；summarized_messages=9；tokens 385 → 659；count=1；summary 非空且由真实模型生成（head: *一句话总结：助手在无法访问本地仓库/技能库（shell 命令被拒绝、无 .md 文件、技能列表为空）的情况下，已用约 250 字中文交付了 Fish Harness 的介绍，正待继续回答安全边界、测试策略与待验证发布事项。*

## Go...） |
| 错误隔离/恢复 | PASS | 无效模型事件：['session_created', 'turn_started', 'user_message', 'step_started', 'error', 'turn_aborted']；bad_reply 为空；恢复模型 reply=`RECOVERED_OK` |
| 并发 HTTP 对话 | PASS | A status=200 reply=`DEEPSEEK_CONCURRENT_A`；B status=200 reply=`DEEPSEEK_CONCURRENT_B` |

## 发现与说明

- 真实压缩场景中，DeepSeek 返回的摘要较详细：tokens_before=385 → tokens_after=659，短历史下压缩后 token 反而增加；这是真实观测到的压缩质量/成本问题，后续应调整摘要长度上限或压缩策略（例如更强约束摘要长度、提高 min_reduction 触发重试）。
- 所有场景的 DeepSeek API key 只从环境或 `~/.fish_harness/.env` 读取，未打印、未持久化。
- 无 key 环境运行脚本会输出 `SKIP DeepSeek scenarios: DEEPSEEK_API_KEY not set` 并返回 exit 2，不会伪造结果。
