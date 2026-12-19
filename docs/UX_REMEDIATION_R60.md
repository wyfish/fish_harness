# Apple HIG UX 整改记录（r60）

依据《Fish Harness Electron 前端 UX / Apple HIG 评审》实施。

## 已完成

### P0
- 清除全部 `window.prompt`（Electron 不支持，原 13 处入口会抛错）：统一改用 `ui.tsx` 的 `promptText` + `DialogHost`（role=dialog、aria-modal、aria-labelledby/describedby、htmlFor、required 校验、焦点陷阱、Esc/Enter、焦点归还）。涉及 App 工作区添加/重命名、Chat 附件/链接/会话重命名、Workspaces、Agents 分区、Connections 账号别名、RightPanel 终端标签、Sessions 页重命名。
- `confirmDanger` 改为 async：Electron 经 preload `fishDesktop.confirm` → IPC `fish:confirm` → 原生 `dialog.showMessageBox`（type warning，默认/取消按钮为“取消”，确认按钮文案明确）；浏览器开发模式保留唯一 fallback。25 处调用全部 await。
- 对比度：light tertiary `rgb(101,106,113)`、caption `rgb(110,115,122)`、business text `rgb(47,95,208)` 均 ≥4.5:1（白/侧栏底）；dark business text 用 deepseek-400；状态栏/侧栏后端状态字号提升到 12px；新增 `prefers-contrast: more`。

### P1（核心）
- 可访问性：App toast `role=status aria-live`、状态栏 `aria-live`、导航 `aria-label` + `aria-current`、设置入口 `aria-current`、工作区空态 CTA；Chat 消息 `role=log aria-live`、审批 `role=alert aria-live="assertive"`、输入与选择器 aria-label；RightPanel 右侧栏/终端 tablist+tab+aria-selected/aria-controls；Settings/Market/Cron tablist+tab；命令面板 dialog 语义；`ErrorBoundary`；PromptDialog 焦点陷阱与焦点归还。
- macOS 原生壳：`titleBarStyle: 'hiddenInset'` + `trafficLightPosition`；darwin 下侧栏/主区顶部安全区与拖拽区；`backgroundColor` 跟随 `nativeTheme.shouldUseDarkColors`；窗口 bounds 持久化 `window-state.json`；完整菜单（关于、设置…⌘,、新建对话⌘N、新建窗口、显示/隐藏侧栏⌘B、编辑、视图、窗口、帮助）；`app.setAboutPanelOptions`；菜单事件 `fish:menu` 连接渲染层；⌘B 宽屏折叠侧栏。
- 信息架构：设置「设置首页」→「概览」，移除首页的平台/架构/debug 说明，运行环境迁至诊断；设置 tab 语义化；外观增加「跟随系统」；Agents 去掉顶部重复“新建智能体”、0 智能体禁用“清除当前”、表单吸底操作栏；Market 首次空态“安装第一个技能”、零数据禁用批量操作、安装来源文案统一、Tap 索引源表单移入卡片体并加 label/说明；Cron 增加“新建任务”主按钮、空态 CTA、下次运行预览、调度字段 aria-describedby；侧栏工作区空态新增“新建工作区…”；0 计数徽标隐藏；状态栏术语本地化（按需审批/工作区可写/只读/完全访问）。

## 尚未完成（后续建议）
- 全站表单改 TokenField/ColorWell/多选 Picker（Agents 等仍为逗号分隔输入）。
- 所有输入/图标按钮的剩余 aria-label 审计与 VoiceOver 实测、axe-core 自动化、截图回归。
- 路由级 React.lazy 拆包、长列表虚拟化、骨架屏与 Undo/离线横幅。
- 完整 i18n 资源文件与英文/多语言文字；技术术语 tooltip。
- 独立 App Icon / 签名公证 / Sparkle 类更新体验评审。
