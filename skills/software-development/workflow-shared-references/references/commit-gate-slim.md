# 提交门精简模式（slim）——5 条验证

**适用范围（2026-11-27 修复）：只允许 fast / exploratory / investigation / audit。**
`full` / `lean` / `hotfix` / `ai_release` 即使项目写了 slim marker，也必须走
`gate_enforcer.py` 的完整 gate：design/plan、TDD、独立评审、dual-review、final-verification。
`slim` 不能把 `route=full` 降成“标签 + 五关”。

用户 2026-11-25 裁定：把项目侧提交前验证从 12 项文书判定压到 5 条真正有价值的检查。
本包**不安装** git 钩子（见 `0f0b9de`）；项目若需要在提交时卡一道门，用本模式：
钩子（项目自有）调用 `workflow-shared-references/scripts/gate_enforcer.py`，
`gate_enforcer` 检测到 `<state>/precommit-mode.json` 后转调 `scripts/precommit-slim.py`。

## 启用与退出

启用时把下面这份 JSON 落到 `<repo>/.hermes/state/precommit-mode.json`（state 目录应被项目 gitignore）：

```json
{"mode": "slim", "since": "YYYY-MM-DD", "authority": "<谁裁定的>"}
```

```bash
# 自检（在仓库根运行）
python3.11 <pack>/scripts/precommit-slim.py --root <repo> --json

# 退出：删除该文件即回到该路由原本的完整契约（lean/full 为三份 review + 指纹 + final Green 重放）
```

由 agent 写入该 marker 必须走控制器（先 `engage → record`，或用 `write_file`）；
在受 L1.5 约束的 shell 里直接 `cat > .hermes/state/...` 会被判为未授权写入。

## 五关

| 关卡 | 通过条件 | 需要落盘的东西 |
|---|---|---|
| 测试新鲜 | 测试产物（`test-results.xml` / `coverage.json` / `.coverage`）mtime 晚于被改动源码的 mtime | `pytest --junitxml=.hermes/state/test-results.xml`；可选 `tests.json` |
| 构建过门 | `build-evidence.json`：`exit_code` 为 int 0、`output_ref` 指向 state 内非空日志；改了 `frontend/src/**` 时 `frontend/dist/index.html` 必须比源码新 | `build-evidence.json` + 构建日志（typecheck/build/预算/a11y 的 ENFORCE_OK 行） |
| 生产实测 | `prod-verification.json`：`checked_at` 带时区、在 24h 内且不在未来，`checks[]` 每条含非空 `name` + `evidence` | endpoint 状态码、远端/本地 sha256、只读探针结果 |
| 授权范围 | `lane_event` 通过 `tool-guard.validate_lane_event` 且标注 route；改动文件数 ≤ 路由 `max_files`；改动列表不得含 `.env` / `.env.local` | engage → record 产生 |
| 路线门 | `route-contracts.json` 的 `slim_allowed` 必须不为 false；full/lean/hotfix/ai_release 在这里直接 FAIL，转完整 gate | 无需新产物；由 route 决定 |
| 变更说明 | 按 `commit-notes.md` → `spec-lite.md` → `spec.md` 顺序取第一个存在且合规的文件：≥3 个非空行并含「回滚」 | 改了什么 / 怎么验的 / 回滚 / 遗留 |

## 状态件形状

```json
// tests.json（可选，用于把命令与退出码写死）
{"commands": [["backend/.venv/bin/python3.11", "-m", "pytest", "tests/x.py", "-q"]],
 "exit_code": 0, "output_ref": "evidence/<lane>/pytest.log"}

// build-evidence.json
{"command": ["npm", "run", "build"], "cwd": "frontend", "exit_code": 0,
 "output_ref": "evidence/<lane>/build.log"}

// prod-verification.json（checked_at 必须带 +08:00 或 Z）
{"checked_at": "2026-11-25T09:12:00+08:00",
 "checks": [{"name": "backend endpoint", "evidence": "curl ... -> 200（含耗时）"}]}
```

`output_ref` 必须是 state 目录内的相对路径；绝对路径与 `../` 一律判 FAIL。
`commit-notes.md` 用纯 Markdown，四段足够：改了什么 / 怎么验的 / 回滚 / 遗留。

## 边界与限制（实现口径）

- **改动面来自 git**：`git diff --name-only HEAD` + `git ls-files --others --exclude-standard`。
  非仓库、无提交（unborn HEAD）、dubious ownership 等 git 给不出列表的情况一律 FAIL，
  不存在「改动 0 个文件所以全绿」的降级路径。
- **state 目录不计入改动面**，即使项目忘了 gitignore。
- **禁止面只能看到 git 能看到的改动**：`.git/hooks/*` 永不出现在 git 改动列表里，被 gitignore 的
  `.env` 也不会出现。所以这一关真正的防线是「`.env` / `.env.local` 出现在已跟踪或未忽略的改动里即 FAIL」；
  钩子写入保护由 L1.5 的 `.git/hooks` 路径检测承担。
- **`max_files` 只在声明了该值的路由生效**：fast 3 / exploratory 10 / lean 15；full、hotfix、
  ai_release、audit、investigation 未声明，文件数不作限制。
- **必须在仓库根运行**：`--root` 缺省取 git toplevel，state 缺省为 `<root>/.hermes/state`；
  `gate_enforcer.py` 的 `--state-dir` 缺省相对当前工作目录。

## 已知取舍

- 第 3 关是「人写事实、机器验时效」：防不了内容瞎写，这是砍掉 Green 重放的必然代价。
  高风险改动（支付、数据迁移、安全面）仍应走完整门或人工复核。
- 不再有第二人独立审查的机器约束；`dual-review` / `final-verification` 保留为 CI 与高风险场景的质量标准。
- 测试新鲜度对标源码 mtime，重签 `lane_event` 不会要求重跑测试。
- marker 自身无签名：任何能写 state 的进程放一个 marker，就把 12 项门降级为 5 项。这是有意的设计取舍
  （项目自选），不是被强加的门；CI 不写 marker 即始终保持完整契约。

## 不要做的事

- 不要为了让提交过门去改 `.git/hooks/pre-commit`：该路径受 L1.5 保护，需要先
  `waive --kind no-verify`；注意 waive 的 `--reason` 里不要出现 `.git/hooks` 字面量（会被路径检测拦下）。
- 不要篡改 `gate_enforcer.py` 让它放行：那是绕过门，不是配置门。
- 不要手写 `exit_code: 0` 却没有真实执行输出：`output_ref` 必须指向真实日志文件。
