# 桌面上下文管理页 Electron Smoke 回归（r73）

## 补强内容
- `apps/desktop/electron/main.mjs` 新增 `checkSettingsContext(win)`：
  - 在设置页点击 `#settings-tab-context`（上下文管理）标签
  - 轮询等待 ContextPane 加载完成（会话选择器、指标、时间线、检查点卡片、报告）
  - 断言：tab 处于选中态、会话已选择、`上下文指标`/`压缩时间线`/`检查点与恢复`/`上下文报告` 均渲染、无错误 alert
  - 对上下文管理 tab 单独执行 a11yAudit，issueCount 必须为 0
- smoke 页面循环在 settings 页调用该审计，并累加 a11y 问题数
- smoke 结果新增 `settings_context` 字段；`ok` 条件要求 settingsAudit 指标渲染成功
- 新增 `tests/test_r73_context_smoke.py` 源码回归断言。

## 实测
`npm run smoke`（构建 + Electron 实跑）：
- `ELECTRON_SMOKE_OK`
- `settings_context: {tabActive: "true", hasSessionSelect: true, hasMetrics: true, hasTimeline: true, hasCheckpoints: true, hasReport: true, alert: "", a11y_issues: 0}`
- 14 页渲染通过，a11y_issues=0，narrow/parity/sidebar/library 回归通过。
