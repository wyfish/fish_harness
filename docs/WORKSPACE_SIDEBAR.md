# 左侧边栏工作区功能（对齐 DeepSeek Harness Workspace）

## 功能

- 侧栏顶部 `WorkspaceBrowserSection`：
  - “工作区”标题 + `+` 按钮；
  - 工作区行：展开/折叠、文件夹图标、名称、会话数、当前工作区高亮；行内“新建对话”按钮与“…”菜单（新建对话、重命名工作区、在设置中管理、删除工作区）；
  - 展开显示属于该工作区的会话（按 `workspace_id` 归属；置顶优先，按更新时间倒序）；空工作区显示“暂无会话”；
  - “未分组”收纳没有 `workspace_id` 或引用已删除工作区的会话；
  - 工作区标题右侧 `+` 打开 NSOpenPanel 选择目录，创建 WorkspaceStore 记录并设为当前工作区（底部不再重复“添加工作区…”按钮）。
- 会话行操作：
  - 点击打开会话（同步当前工作区与 workspace slug）；
  - “…”/右键菜单：重命名会话、分叉会话、标为已读/未读、置顶/取消置顶、复制会话 ID、移动到工作区（含“未分组”）、归档会话、删除会话；
  - 当前会话高亮、未读蓝点、置顶图标。
- 数据闭环：
  - `APIClient.createSession(title:workspaceId:)` 写入 `workspace_id`；
  - `AppModel.createSession(in:)` 在工作区创建会话并打开；
  - `AppModel.sendChat` 新建会话时携带当前工作区 `workspace_id`；
  - `AppModel.openSession` 根据会话 `workspace_id`/cwd 同步 `chatWorkspace`；
  - 后端 `POST /sessions` 若带 `workspace_id` 则使用工作区 `primary_path` 作为会话 cwd；
  - 后端 `WorkspaceStore.rename` + `PUT /api/v1/workspaces/{key}`；
  - 对话内会话列表分组标签由 WorkspaceStore 名称解析（不再显示 workspace id）。

## 验证

- 测试 `tests/test_r51_workspace_sidebar.py`（3 项）：WorkspaceStore/API rename、Sidebar source、APIClient/AppModel 接线。
- 全量 531 tests OK；重建 `dist/FishHarness.app`。
- 用临时 home 预置 Fish Harness / 文档项目两个工作区、工作区会话、置顶会话、未分组会话，1200×820 快照 `/tmp/r51_wide2.png` 视觉确认“工作区/未分组/添加工作区…”与嵌套会话显示正常。


## 侧栏顺序（对齐 DeepSeek Harness，r52）

DeepSeek Harness 侧栏结构为：品牌行 → 全局导航行 → 工作区区块 → 底部固定设置。
Fish 已调整为相同顺序：品牌行 → 主导航（对话/智能体/连接/技能与插件/资源库/例行任务/收件箱/审阅）→ 工作区浏览器（8px 间距）→ 底部固定设置。
1200×820 快照 `/tmp/r52_wide.png` 视觉确认工作区位于主导航下方。
