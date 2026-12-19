# 对话 Markdown 渲染（r63）

## 实现
- `apps/desktop/src/markdown-core.ts`：纯函数 Markdown 解析器（零依赖）。
  - 块级：标题 1–6、段落、围栏代码块（``` / ~~~ + 语言）、无序/有序/任务列表、引用、GFM 表格（含左/中/右对齐）、分割线。
  - 行内：粗体、斜体、删除线、行内代码、链接、自动链接、图片、换行、反斜杠转义。
  - 安全：`sanitizeUrl` 只允许 http/https/mailto；原始 HTML 保持文本，不执行。
- `apps/desktop/src/Markdown.tsx`：React 元素输出，不使用 dangerouslySetInnerHTML；链接通过 window.fishDesktop.openExternal 打开；代码块带语言 + 复制按钮；表格/任务列表可访问。
- `Chat.tsx` 主对话 assistant 消息（含流式 live）与 `RightPanel.tsx` 侧栏对话 assistant 消息使用 `<Markdown text={...} />`；用户消息保持原始文本。
- `index.html` CSP img-src 增加 https:。
- `styles.css` 增加 .markdown / .md-code / .md-table 等浅深色自适应样式。

## 验证
- `src/markdown-core.test.ts`：URL 安全、标题/行内、围栏代码、列表/任务/引用、表格对齐、原始 HTML 与不安全链接。
- `tests/test_r63_markdown.py`：源码接线、安全约束、CSP、CSS 类。
- npm typecheck；vitest 15；Electron smoke（a11y_issues=0）；Python 564 tests OK。
