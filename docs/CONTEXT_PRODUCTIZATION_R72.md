# 上下文管理 v2 产品化收尾（r72）

## 1. 桌面端上下文观测与恢复
- 后端 API：
  - `GET /api/v1/context/checkpoints?session=<id>`：列出会话/全局检查点（仅 context_checkpoints 根目录下，含 created_at/reason/message_count/tokens_before）。
  - `POST /api/v1/context/restore`：`{session_id, checkpoint, mode: branch|inline}`；校验 checkpoint 路径必须位于 `context_checkpoints` 根目录内，防路径穿越；复用 verify checksum/session 的 restore_checkpoint。
- 桌面 UI（设置 → 上下文管理）：
  - 会话选择 + 刷新
  - 指标卡：窗口/占用/压缩次数/节省 tokens/阻塞/降级/thrash/健康/事实账本
  - 压缩时间线：trigger、tokens_before→after、degraded/error 徽标
  - 检查点与恢复：列出检查点，支持“分支恢复”和“原地恢复”
  - 原始上下文报告 JSON 折叠展示
- api.ts 新增 contextCheckpoints / restoreContext。

## 2. 真实 provider 长程评测
- `scripts/context_eval.py --live --rounds N [--home PATH]`：
  - 通过正常 config/env 路径构造 provider；密钥不打印不落盘。
  - 运行多轮 seeded pinned 约束 + staged compaction + ledger 回填；
  - 输出 mode/rounds/compactions/pinned_facts/pinned_fact_retention/degraded_summaries/provider/model/deterministic/passed。
- 实测（deepseek/deepseek-flash，rounds=1）：compactions=1、pinned_fact_retention=1.0、degraded_summaries=0、passed=true。
- 测试支持注入 fake provider，不触发真实网络。

## 3. 多模态图片 offload 接入
- `context_images.prepare_messages_for_provider(messages, provider, config)`：
  - 文本 provider（supports_images=false）：所有 image block → 只读路径占位文本；
  - 视觉 provider（supports_images=true）：保留最新 max_images 张，超预算旧图 offload；
  - `context_image_offload` 开关可关闭；不修改输入。
- loop 在 build_messages 后、provider 调用前执行 offload，并发出 `image_offload` 事件（offloaded/supported/reason/targets）。
- provider 能力位：
  - OpenAICompatProvider 默认 supports_images=false/max_images=0；
  - build_single_provider 支持 `provider_supports_images` / `provider_max_images` 配置；
  - Mock/Echo 默认不支持图片。
- ContextMeter 继续按图片 token（默认 765/图，可配）计价。

## 验证
- 新增 tests/test_r72_productization.py（6 tests）：图片 offload 文本/视觉/关闭、provider 能力、桌面检查点 API + 恢复 + 路径穿越拒绝、UI 源码检查、CLI 恢复、live eval（fake provider）。
- Python 全量：635 tests OK（skipped 94）。
- 桌面：npm run typecheck 通过；vitest 15 tests OK。
- 真实 provider eval：deepseek-flash rounds=1 passed=true。
