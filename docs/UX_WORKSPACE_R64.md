# DeepSeek 工作区侧栏复刻与资源库修复（r64）

## 背景
用户要求严格复刻 DeepSeek Harness 桌面端左侧栏工作区，并逐页排查前端问题：
- 对话不能删除、hover/信息栏被遮挡、popover 被侧栏容器裁切；
- 资源库图片文件名与缩略图/元数据重叠；
- Settings 常用设置列表行距塌陷；Library/Agents/Cron 等页面按钮与布局问题。

## 工作区功能对照（DeepSeek Harness → Fish Harness）
| DeepSeek | 实现 |
|---|---|
| 视图选项（分组/排序/归档筛选） | 视图选项 fixed popover：按工作区/单列表、最近更新/按名称、隐藏已归档/全部对话（显示已归档）/仅已归档 |
| 会话搜索 | 工作区搜索框：标题/ID/工作区/归档状态过滤、清除、结果列表、无匹配提示 |
| 工作区行（文件夹/展开/悬停操作/菜单） | 展开/折叠、打开/关闭文件夹、计数、新建会话、操作菜单；定宽操作区避免挤压标题 |
| 工作区菜单 | 新建对话、重命名、在工作区设置中管理、归档所有会话、删除工作区 |
| 会话行（状态点/标题/时间/悬停菜单） | role=treeitem、状态点/未读/归档图标、置顶图标、相对时间、悬停/focus 快捷置顶/归档/菜单 |
| 会话菜单 | 重命名、置顶/取消置顶、标为已读/未读、分叉、复制 Session ID、移动到工作区、归档/取消归档、删除会话 |
| Hover Card 信息卡 | workspace/session fixed 信息卡，650ms 延迟，pointer-events:none，不被裁切 |
| 归档/置顶撤销 | 置顶/归档 toast 带“撤销”动作 |
| 删除会话 | 会话菜单 danger 项 + confirmDanger 二次确认；删除当前会话同步清空 Chat 与 localStorage |
| 未实现（受后端限制） | 拖拽手动排序（后端无 order 字段）、workspace-tree 分组、DeepSeek 5 条水位“展开其余会话”；当前列出全部并按置顶+更新时间/名称排序 |

## 资源库修复
- 根因：全局 `button { height: 32px }` 使卡片按钮高度固定，内容溢出重叠。
- 修复：全局 `min-height: 32px; height: auto`；image-card 专用 `height: auto`；真实缩略图懒加载（IntersectionObserver + libraryPreview 相对路径）；4:3 缩略图 + 2 行文件名 + 目录/大小独立行；tablist/tab；骨架屏；空态；根目录中间省略；后端跳过 build/resources/release/coverage/target/__MACOSX 等目录。

## 逐页排查修复
- Settings：常用设置链接行高恢复（min-height:44px），侧栏设置 active 高亮。
- Agents：表单顶部常驻创建/保存按钮；分区空值禁用；上移/下移 aria-label。
- Cron：无任务时详情提示“创建任务后在此查看详情。”；创建操作栏吸底。
- Chat：unknown session 清理；删除当前会话回到空态；onSessionChange 同步侧栏高亮。
- 全局 `.main` 底部 56px 安全留白；hover/popover fixed 层级不被遮挡。

## 验证
- Python 572 tests OK（skipped 94）；test_r64 8 项。
- npm typecheck；vitest 15；Electron smoke：
  - sidebar footerOverlap=false / footerVisible=true
  - 会话菜单含 删除会话，hover 信息卡出现，Escape 关闭 popover
  - library cards=1 thumbsLoaded=1 issues=[]
  - a11y issueCount=0（seed 工作区/会话后）
- 截图逐页复查：chat / library / settings / agents / sessions / workspaces / overview / connections / market / cron / models / mcp / config / gateway。
