# Electron 全功能迁移与 Swift 退场（r57）

本文件记录 SwiftUI macOS 桌面（`desktop/`）全部功能迁移到 Electron（`apps/desktop`）的对照关系。r57 完成后 Swift 实现、构建脚本与旧 App 已删除，Electron 成为唯一桌面主线。

## 1. 功能映射

| Swift 实现（已删除） | Electron 等价实现 |
|---|---|
| `AppEntry.swift` / `FishHarnessApp.swift` 壳与窗口 | `apps/desktop/electron/main.mjs`：最小窗口 400×620、加载 renderer、生成 token、启动 Python 后端、菜单/外链/文件对话框 |
| `ShellViews.swift` 侧栏、窄窗、状态条 | `src/App.tsx` + `src/styles.css`：主导航（对话/智能体/连接/技能与插件/资源库/例行任务）、工作区浏览器（主导航下方，8px 间距）、底部固定设置、<1024px overlay 侧栏、底部状态条 |
| `CommandPaletteView.swift` | `src/App.tsx` ⌘K 命令面板：页面跳转、新建对话、添加工作区、切换主题、刷新；⌘N 新对话、⌘, 设置、Esc 关闭 |
| `AppearanceSettingsView.swift` | 设置 → 外观与键位：深色/浅色、字体缩放 0.85–1.3x、快捷键说明 |
| `Models.swift` `ChatView` 对话 | `src/Chat.tsx`：流式事件（poll runStatus）、工具调用折叠卡片、审批 allow/deny、停止、排队 steer、压缩、斜杠命令（共享注册表 `/help /new /compact /title /fork /skills /model /reasoning /status /usage /export` + 桌面专属 `/side`，`/` 前缀自动补全）、输入历史、模式/模型/provider/推理强度/智能体/工作区选择器 |
| 思考过程显示/`show_reasoning` | `src/Chat.tsx` 仅当 `configSchema.values.show_reasoning === true` 时渲染 reasoning；配置页可切换，默认 false |
| 附件 + 菜单（文件和照片/链接/文件夹） | `src/Chat.tsx` 附件 chips、@file/@image/@folder/@link 组合文本；`window.fishDesktop.selectFiles/selectDirectory` 原生对话框（preload + IPC） |
| `SessionMenuViews.swift` / `ChatSessionSidebar` | `src/Chat.tsx` 会话搜索与分组（工作区/当前目录），菜单：重命名、分叉、置顶、未读/已读、归档、复制 ID、移动工作区、删除 |
| `WorkspaceBrowserSection` + 工作区 | `src/App.tsx` 工作区浏览器：折叠/计数/当前、新建对话、重命名、管理、删除；`pages/Workspaces.tsx`：添加（原生目录选择）、附加文件夹、解析路径、设为当前；会话绑定 workspace_id/cwd |
| `RightOverviewPanel`：概览/文件/变更/终端/浏览器/侧栏对话 | `src/RightPanel.tsx`：面板宽度拖拽、全屏、6 标签；文件目录/文本/图片预览；Git 变更与 diff；终端多标签/分屏/重命名/轮询/发送/关闭；URL 内嵌浏览器；独立侧栏对话会话 |
| `AgentsView` / `AgentsEditor.swift` | `pages/Agents.tsx`：分区 CRUD/排序、智能体列表/当前切换、编辑器（名称/显示名/描述/模型/provider/权限/工作区/分区/颜色/技能/工具集/禁用工具/MCP/插件/人格 SOUL.md） |
| `Views2.swift` CronView + InboxView 合并 | `pages/Cron.tsx`：任务/运行结果切换、未读数量、搜索、状态分组、任务详情、立即运行/暂停/恢复/删除、日志完整输出、模板使用/立即创建、新建（prompt/script + 预设调度） |
| MarketView：技能 + 插件 | `pages/Market.tsx`：技能搜索/安装（Git/URL/本地目录/zip）/新建/编辑/更新/卸载/审计/Taps；插件：内置配置、CUA 状态/opt-in/权限/计划、语音配置/朗读、发现/索引、创造模式草稿/保存、已安装启用/停用/删除/安装 |
| `SkillsView` / `SkillDetailSheet` | `pages/Market.tsx` 技能详情（描述/SKILL.md 编辑/支持文件预览/保存/卸载） |
| `ConnectionsViews.swift` / `ConnectorOAuthViews.swift` | `pages/Connections.tsx`：应用账号连接/断开/重命名；消息平台字段/保存/启用/配对审批/撤销/微信扫码链接轮询；连接器目录/启用/OAuth start/回调/打开授权页 |
| `GatewayView` + 远程设备/消息 | `pages/Gateway.tsx`：网关状态/适配器、路由、平台配对审批、远程设备配对码/撤销、远程客户端状态/拉取/发送消息 |
| `MCPView` | `pages/Mcp.tsx`：stdio/HTTP 添加（命令/参数/env/url/headers/trust/include/exclude）、导入配置、测试、工具列表与过滤、启用/停用/删除、活动日志 |
| `ModelsView` / `Providers` / `Catalog` | `pages/Models.tsx`：当前模型/上下文窗口、按 provider 模型列表、设为当前/移除、Provider 添加/编辑/删除/测试/同步模型/密钥只写、目录搜索、Hermes 导入 |
| `ConfigView` + `ConfigFieldRow` | `pages/Config.tsx`：分组类型化字段（bool/select/number/text/textarea）、搜索、保存、重置、修改/未保存徽标、Raw 高级编辑、有效配置预览 |
| `LibraryView` / `LibraryPreviewSheet` | `pages/Library.tsx`：图片/文件/链接分栏、搜索、文本/图片预览、链接外部打开 |
| `ProfilesView` / `SettingsHomeView` | `pages/Settings.tsx`：设置首页快捷入口、配置档案创建（克隆）/切换/删除、外观与键位、项目信任、诊断（desktop config/doctor/context） |
| `SessionsView` / `OverviewView` | `App.tsx` 内置页面：概览统计/doctor/context；会话列表全量/归档、重命名/分叉/置顶/归档/导出 markdown/删除 |
| `NSSavePanel` 导出 | 会话导出生成 Blob 下载 `.md` |
| `NSOpenPanel` | Electron `dialog.showOpenDialog` IPC |
| 已移除能力：轨迹 / 收件箱独立页 / 审阅 | 按用户要求移除：轨迹不出现在右侧栏；收件箱合并进例行任务→运行结果；审阅不在左侧主栏（后端 route 仍保留为休眠能力） |

## 2. 删除的 Swift 实现

- `desktop/` 全部 SwiftUI/AppKit 源码、`desktop/Core` SwiftPM、`desktop/tools`、entitlements/Info.plist
- `scripts/build_desktop_app.sh`、`scripts/test_desktop.sh`、`scripts/sign_notarize.sh`
- `scripts/e2e/desktop_snapshot_e2e.py`、`scripts/e2e/desktop_pages_snapshot_e2e.py`、`scripts/e2e/png_diff.swift`
- `dist/FishHarness.app`（旧 Swift 构建产物）

## 3. 验证

- `cd apps/desktop && npm run typecheck`：通过
- `npm test`：8/8（api + backend 单测）
- `npm run build`：React/Vite 构建通过
- `npm run smoke`：`ELECTRON_SMOKE_OK`
  - 窄窗 400×620：侧栏 overlay 隐藏、会话栏隐藏、仅对话区、composer 可见、打开导航按钮可见
  - 宽窗 1400×900：主导航 6 项（对话/智能体/连接/技能与插件/资源库/例行任务），工作区浏览器存在，无 收件箱/审阅；右侧 6 标签（概览/文件/变更/终端/浏览器/侧栏对话），无 轨迹
  - 14 个页面全部成功渲染：overview/sessions/agents/connections/market/library/cron/workspaces/mcp/gateway/models/config/settings/chat
  - `/config/schema` 含 `show_reasoning` bool 默认 false
  - `/overview`、`/chat` 通过
- Python 后端全量 unittest（Swift 专属 UI 源码断言在 r57 退役并跳过，等价行为由 Electron smoke/typecheck 覆盖）

## 4. 已知平台边界（如实保留）

- 终端在 Windows 依赖 POSIX PTY 差异，需后续接 ConPTY；macOS/Linux 已可用。
- 浏览器标签使用 iframe，受目标站点 CSP/X-Frame-Options 限制；没有独立浏览器进程隔离。
- 微信二维码当前显示扫码链接（未内置二维码图像渲染）。
- CUA / Seatbelt 仍为 macOS 专属；Linux/Windows 页面会如实显示不可用。
- 真实 Linux/Windows 主机与 GitHub Actions 尚未实跑（本机无 remote）。

## r59 DeepSeek Harness 视觉系统

- 桌面端视觉完整切换为 DeepSeek Harness 设计语言：light 默认（白色舞台、#f9fafb 侧栏、DeepSeek 蓝 #4176e6）、dark 对应 DeepSeek dark tokens；280px 侧栏、748px 聊天列、28px 圆角输入卡、32px 圆形发送/添加按钮；右侧栏默认隐藏；左侧工作区紧贴主导航下方并自身滚动。
