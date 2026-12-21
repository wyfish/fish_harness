# Fish Harness 跨平台桌面（Electron + React）架构

## 目标

对齐 Hermes Desktop 的实现方式：**Electron 壳 + Web 渲染层 + 本地 Python HTTP 后端**，以同一套前端代码支持 macOS / Linux / Windows。r57 已完成 Swift 功能全量迁移，**SwiftUI/AppKit 原生实现已删除**，Electron 是唯一桌面主线。迁移映射见 `docs/ELECTRON_MIGRATION.md`。

## 目录

- `apps/desktop/electron/main.mjs`：Electron 主进程；启动并管理 Python 后端；生成/传递 `FISH_CONSOLE_TOKEN`；解析 `FISH_CONSOLE_PORT=`；创建 BrowserWindow（contextIsolation=true、nodeIntegration=false）；实现 `--smoke`。
- `apps/desktop/electron/backend.mjs`：跨平台后端进程管理：`process.platform` 候选 Python（`FISH_PYTHON`、`Resources/python/bin/python3`、`python.exe`、`python3.11`/`python3`/`python`）；`PYTHONPATH` 指向打包 backend 或开发 src；Windows `taskkill` 清理；stdout 协议解析。
- `apps/desktop/electron/preload.mjs`：`contextBridge.exposeInMainWorld('fishDesktop', ...)` 仅暴露配置读取 IPC。
- `apps/desktop/src/`：React 18 + TypeScript + Vite 渲染层；`api.ts` 统一 `/api/v1` 客户端与 `X-Fish-Token`/`X-Fish-Device-Token` 头；`App.tsx` 提供概览、对话（流式 + 工具审批）、会话、智能体、工作区、定时任务、技能、插件（内置/CUA/语音/发现/创造模式）、MCP、连接器 OAuth、网关/远程设备/远程消息、模型、配置、资源库、收件箱、审阅、设置。
- `apps/desktop/electron-builder.config.cjs`：mac（dmg/zip）、win（nsis）、linux（AppImage/deb）目标与 `extraResources` backend/python。
- `apps/desktop/scripts/stage-backend.mjs`：复制 `src/fish_harness` 到 `resources/backend/src/fish_harness`；设置 `FISH_EMBED_PYTHON` 时复制独立 Python 运行时到 `resources/python`。

## 开发与验证

```sh
cd apps/desktop
npm install
npm run typecheck
npm test
npm run build
npm run start
npm run smoke
```

`npm run smoke` 已在 macOS 验证：隐藏窗口加载 renderer（`window.__FISH_READY__ === true`）、本地后端 `/api/v1/overview` 与 `/api/v1/chat` 通过，输出 `ELECTRON_SMOKE_OK`。
`npm run stage:backend` + `FISH_EMBED_PYTHON=...` 已验证 staged 后端与内嵌 Python 运行时能独立启动并响应 `/api/v1/overview`。

## 跨平台打包

- `npm run dist:mac`：macOS dmg/zip（可配置 Developer ID 签名/hardened runtime entitlements，见 `build/entitlements.mac.plist`）。
- `npm run dist:win`：Windows nsis。
- `npm run dist:linux`：Linux AppImage/deb。
- 打包后 Python 后端位于 `resources/backend/src`；若设置 `FISH_EMBED_PYTHON`，独立 Python 位于 `resources/python`，主进程优先使用它，否则回退到 `FISH_PYTHON` 或系统 Python。
- CI `.github/workflows/ci.yml` 新增 `desktop` matrix（macos-14 / ubuntu-latest / windows-latest），执行 typecheck、unit tests、renderer build、stage backend；macOS 额外执行 Electron smoke。

## 兼容边界

- 当前本机验证环境是 macOS；Linux/Windows 行为通过跨平台 Python 路径解析单测和 CI matrix 配置覆盖，尚未在真实 Linux/Windows 主机实跑。
- macOS 专属能力（CUA helper、Seatbelt）不适用于 Linux/Windows；Electron 版 CUA 页面会如实显示 helper 不可用，Linux/Windows 可使用终端/文件/技能/插件/MCP/网关等核心能力。Swift legacy App 已删除。
- 现有 Python 后端 `terminals.py` 依赖 POSIX PTY；Windows 终端页面需后续接入 ConPTY/平台适配（本重构先完成桌面壳与核心页面跨平台化）。


## 窄窗口布局（r48，对齐 Hermes）

- Electron 主窗口最小尺寸 400×620（对齐 Hermes `window-state.ts` 的 `MIN_WIDTH=400`、`MIN_HEIGHT=620`）。
- 宽度 < 1024px（Hermes `below wide`）时：侧栏变为 overlay sheet（`transform: translateX(-105%)` + `visibility: hidden`），默认仅显示全宽对话区；`.chat-sessions` 隐藏；对话区使用 `--chat-min-width: 28rem`（Hermes 令牌）；左上角显示 `.sidebar-reveal`“打开导航”按钮，点击 `.sidebar-scrim` 关闭。
- 默认页为“对话”；宽窗（≥1024px）恢复固定侧栏；`npm run smoke` 实测 400×620 窄窗：`sidebarHidden=true`、`chatSessionsHidden=true`、`chatPageVisible=true`、`composerVisible=true`、`revealVisible=true`、`chatMinWidth=384`。


## Swift legacy 窄窗同步（r49）

- `desktop/AppEntry.swift`：`frame(minWidth: 400, minHeight: 620)` + `.defaultSize(width: 1200, height: 800)`，窗口可真正拖到 400px。
- `desktop/ShellViews.swift`：`GeometryReader` 检测 `<1024px`，侧栏改为浮层（`NarrowSidebarState` + 遮罩 + 左上角“打开导航”按钮），`ChatView` 在窄窗隐藏 `ChatSessionSidebar` 与 `RightOverviewPanel`，对话区使用 `min(380, geo.size.width)` 最小宽度，仅保留消息区与输入区。
- `desktop/FishHarnessApp.swift`：支持 `FISH_WINDOW_WIDTH` / `FISH_WINDOW_HEIGHT` 测试窗口尺寸。
- 重建 `dist/FishHarness.app`；400×620 实测快照 `/tmp/r49_narrow.png`（400×652 2x? 实际 400×652），视觉确认仅显示对话区、输入框、发送按钮和“打开导航”按钮。


## Swift legacy 窄窗细节修复（r50）

- 底部状态条不再出现横向滚动条：`ResponsiveBar` 增加 `fishHideScrollIndicators` 环境开关（状态条置 true，仍保留原有响应式回退能力）；窄窗下状态条只显示工作区、permission_mode 与设置入口，隐藏审批/模型/版本长文本以避免溢出。宽窗仍显示完整信息。
- 窄窗顶部为折叠按钮保留独立顶栏（约 46px 高），对话标题栏位于其下方，不再与“打开导航”按钮重叠；侧栏浮层打开时覆盖顶栏区域。
- 重建 `dist/FishHarness.app`；400×620 快照 `/tmp/r50_narrow.png` 视觉确认：按钮不重叠标题栏、状态条无左右滚动条、仍仅对话区域。

## r57 全功能迁移与 Swift 移除

- Electron 侧栏：对话 / 智能体 / 连接 / 技能与插件 / 资源库 / 例行任务 + 工作区浏览器（位于主导航下方）+ 固定设置入口；二级页面：概览 / 会话 / 工作区管理 / 模型 / 配置 / 网关 / MCP / 设置（配置档案、外观与键位、项目信任、诊断）。
- Chat：SSE/轮询流式事件、工具调用卡片、审批 allow/deny、停止、steer 排队、压缩、斜杠命令（共享注册表 `/help /new /compact /title /fork /skills /model /reasoning /status /usage /export` + 桌面专属 `/side`，`/` 前缀补全菜单）、推理过程默认隐藏（配置 `show_reasoning` 可开启）、附件（文件/照片/链接/文件夹，原生 dialog IPC）、会话分组与菜单（重命名/分叉/置顶/未读/归档/复制 ID/移动工作区/删除）、右侧栏（概览/文件/变更/终端/浏览器/侧栏对话）。
- 页面：Agents（分区、人格、模型、工具集、技能、工作区）、Workspaces（目录、附加文件夹、当前工作区、路径解析）、Market（技能安装/编辑/审计/Taps；插件内置/CUA/语音/发现/创造模式/已安装）、MCP（stdio/HTTP、trust、include/exclude、测试、日志、导入）、Connections（应用账号、消息平台、连接器 OAuth）、Gateway（状态/路由/配对/远程设备/消息）、Models（当前模型、模型列表、Providers CRUD、密钥只写、测试、同步、目录搜索、Hermes 导入）、Config（类型化 schema + Raw）、Library（图片/文件/链接预览）、Settings（配置档案、外观/字体缩放、键位、项目信任、诊断）、Sessions/Overview。
- 删除：`desktop/` 全部 Swift 源、`desktop/Core` SwiftPM、`scripts/build_desktop_app.sh`、`scripts/test_desktop.sh`、`scripts/sign_notarize.sh`、Swift 快照 E2E 脚本与 `dist/FishHarness.app`。
- CI：Python job 移除 Swift 测试/构建步骤；桌面 matrix 保留 typecheck、vitest、renderer build、stage backend 与 macOS Electron smoke。Electron smoke 实跑：窄窗 400×620 布局、宽窗主导航/工作区区域/右侧 6 标签、14 个页面渲染、`show_reasoning` schema 默认 false、backend overview/chat。
