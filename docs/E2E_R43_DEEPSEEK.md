# Fish Harness 真实 DeepSeek E2E 报告（r43）

- 日期：2026-12-19
- 模型：`deepseek-flash`
- Base URL：`https://api.deepseek.com/v1`
- 凭据：仅从环境或 `~/.fish_harness/.env` 的 `DEEPSEEK_API_KEY` 读取，脚本不打印、不落盘 key 值
- 脚本：`scripts/e2e/deepseek_e2e.py`
- 结果：`ok: true`，耗时约 5.34 秒

## 验证内容

1. 核心运行时（FishAgent + 真实模型 + 工具调用）
   - 用户要求模型调用 `write_file` 创建 `deepseek_e2e.txt`，内容 `DEEPSEEK_REAL_E2E_OK`
   - 实际事件：`session_created → turn_started → user_message → step_started → assistant_message(tool_calls=write_file) → tool_result → step_started → assistant_message → turn_completed`
   - 文件真实写入且内容校验通过
   - 最终回复：`DEEPSEEK_REAL_E2E_OK`

2. 认证桌面 HTTP API（ConsoleServer require_auth=True + X-Fish-Token）
   - `POST /api/v1/chat`，JSON body + `X-Fish-Token`
   - HTTP 200，回复：`DEEPSEEK_HTTP_OK`
   - 会话 ID 正常返回

## 说明

- 本轮同时验证真实 DeepSeek API 可达、模型名 `deepseek-flash` 可用、工具调用参数/结果链路正常、桌面 API 认证路径正常。
- 未在脚本中打印或保存任何密钥内容。
