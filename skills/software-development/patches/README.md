# L1.5 Guard Patches

> **状态：已被插件取代（2026-12-02）。** 上游 `c81362cc59` 把 `model_tools.py` 拆成
> `tools/schemas.py` + `tools/calls.py`（该文件现为 20 行兼容 shim），四个补丁在
> forward/reverse 两个方向都无法应用，`verify-patch-replay.sh` 在步骤 3b
> （clean origin/main 动态重放）必然失败。守卫逻辑已原样移植到
> `$HERMES_HOME/plugins/l15-workflow-guard/`（`pre_tool_call` + `post_tool_call` 钩子，
> 不修改任何核心文件），`hermes plugins enable l15-workflow-guard` 后生效。
> 本目录保留为历史工件与取证材料，**不再作为安装路径**；下面的 apply/verify 流程仅用于
> 追查旧基线。

Hermes 核心运行时补丁（历史），增强入口控制器的强制能力。

## 何时使用

Hermes Agent 更新（`git pull`、重装、版本升级）后，运行：

```bash
bash patches/apply-l15-patches.sh
```

脚本对已登记的历史状态使用完整文件 SHA-256 判别，
不是靠 `_evaluate_l15_guard` marker 跳过。对更晚的上游版本，不要求把每个新 `model_tools.py` SHA 加入清单：

- 只接受 Git 根目录就是 runtime、`HEAD` 与 `refs/remotes/origin/main` 相同、且 `HEAD` 是 `current_baseline_commit` 后代的仓库。
- `model_tools.py` 必须受 Git 跟踪、索引中无该文件的暂存修改，且待安装文件必须逐字节等于 `git show HEAD:model_tools.py`。
- 在隔离 scratch 中试应用完整性已校验的 current-guard patch；应用后仍须通过 Python 3.11 编译和 schema2 AST 指纹验证，随后才原子发布。
- 已安装状态通过从同一干净 `HEAD` 重建「上游文件 + 完整性已校验 patch」并逐字节比较来确认；不新增整文件 SHA。patch 冲突、额外本地编辑或错误 postimage 一律拒绝。

可动态识别的上游状态是由 Git 跟踪关系、patch applicability 与 AST 契约共同约束的，不会自动兼容任意分支或任意改写。

- 历史干净基线：依次应用 guard patch 与 live-upgrade patch；每个阶段的 postimage hash 都必须匹配。
- 当前登记的上游干净基线：应用 `hermes-l15-current-guard.patch`，并校验完整 postimage。
- 后续干净 `origin/main`：不登记新整文件 SHA；验证 Git ancestry、HEAD 字节、patch 重建和 schema2 AST 后应用同一增量 patch。
- 已知旧 guard：先用 `hermes-l15-schema2-upgrade.patch` 升级三 token 函数，再应用 live-upgrade patch。
- 先前批准的 schema2 postimage：只应用 live-upgrade patch 到当前已批准版本。
- 当前版本：完整文件 hash + 三函数 AST 校验通过才无写入幂等返回。
- 任何额外 model_tools.py 本地 edit、非受信任 Git 状态、patch 冲突或 AST 不匹配：exit 1，原文件不动；不自动三路合并、不吞改动。

The installer preserves the live runtime. Historical states retain exact preimage/postimage checks; later clean origin/main descendants use Git ancestry, exact HEAD-byte comparison, integrity-pinned patch reconstruction and schema2 AST checks instead of a new whole-file SHA. Unknown/custom preimages still fail closed.

安装工具固定 **Python 3.11**（AST fingerprint 与解释器版本绑定，可用 `L15_PYTHON` 指定 3.11 路径）。
候选 patch 在 `$HOME/.hermes/cache/scratch` 隔离验证，`L15_PATCH_SCRATCH` 可指定已存在目录；
仅完整 postimage/AST 校验后原子发布。manifest 是发行工件完整性校验，不是可信发布者认证。
本地 custom 改动须人工审核；脚本明确阻断而不声称兼容。对干净上游提交，只有 Git/patch/AST 条件全部满足才自动安装。

## 包含的增强

### 1. 终端写检测（30+ 种模式）
`_resolve_terminal_write_targets()` 检测：重定向（`>`, `>>`, `2>`, `&>`）、`tee`、`sed -i`、
`dd of=`、`cp/mv/install`、`touch`、`mkdir`、`ln`、heredoc、`curl -o`、`wget -O`、`tar`、
`zip/unzip`、`git clone`、`rsync`、`pip install --target`、行内 Python（`open`/`Path.write_text`/
`subprocess`）、`perl/ruby/node -e`、编译器（`gcc/clang/go build -o`）、`openssl`、`scp`、
`sqlite3`、`chmod/chown`、混淆标记、通用绝对路径兜底。

### 2. cd-aware 相对路径解析（R1）
相对写目标同时按宿主 cwd 与命令内每个 `cd <dir>` 双解析，堵
`cd <proj> && echo x > f.py` 绕过与自铸 `lane_event.json`。

### 3. hermes 配置豁免白名单化（R2）
只豁免 `HERMES_HOME` 下的明确子目录（`skills/plugins/config/state/…`），不再豁免整个 home 树。

### 4. fail-closed（R3）
令牌损坏、时间戳不可解析、守卫异常 → 阻断（而非放行）。

### 5. 令牌严格校验（R4/R5）
拒绝未来时间戳；route 必须属于已知 lane 枚举；新鲜度 6 小时。

### 6. HMAC 签名（R6）
`lane_event.json` 携带 HMAC-SHA256 签名。密钥在 `~/.hermes/state/workflow_guard.key`
（权限 600，首次签发自动生成）或 `HERMES_WORKFLOW_GUARD_SECRET` 环境变量。守卫验签，
缺失/不匹配即阻断。签发方：`scripts/tool-guard.py` engage → record 两步流程（router 先 engage 生成一次性 nonce，operator 再 record 验证 nonce 后签发）。

### 7. execute_code 内嵌写检测（堵 P1-2）
`_resolve_code_write_targets()` 递归扫描内嵌 `terminal()` 命令串，并新增
`shutil.copy/copyfile/move`、`os.system/popen`、`subprocess(..., shell=True)` 检测。
`write_file`/`patch`/`open` 同时匹配位置与关键字参数形式（如
`write_file(path='x')`、`patch(path='x')`、`open(file='x', mode='w')`），
堵关键字参数绕过。

### 8. 拦截工具（11 个）
`write_file, patch, terminal, execute_code, delegate_task, skill_manage, cronjob,
browser_click, browser_type, browser_press, process`。

### 9. 未初始化项目拦截
写入到有 `.git` 但无 `.hermes/state/` 的项目时，返回明确错误引导初始化。

### 10. 绕过开关移除
`HERMES_WORKFLOW_GUARD=0` 不再生效。

### 11. 终端只读白名单（R7）
无有效令牌时，terminal 命令若非「可证明只读」（白名单前缀 + 无管道/分号/替换/单&后台），
把运行时 cwd 的受管项目视为潜在写目标并拦——堵 `python3 script.py`/`make`/`npm install`/
`git checkout` 等静态黑名单漏掉的间接写。`&&` 链按子命令逐段判断：每个子命令都只读
（如 `cd X && grep Y`）才算只读；含 `rm`/`tee` 等写命令仍拦。

### 12. 文件系统权限闸（R9，位于 tool-guard.py）
`tool-guard.py lock` 将项目代码文件 chmod 去写位（444），`unlock`/`record` 恢复。
OS 层拒绝写，是唯一「静态分析被绕过时仍生效」的一层。

## 边界（诚实声明）

本补丁（R1–R7）+ tool-guard.py（R6 签发 + R9 权限闸）显著抬高绕过门槛，但**不是绝对
安全边界**。残余风险：蓄意模型作为文件属主可 `chmod 644` 恢复 R9 的只读、可读取密钥文件
伪造 R6 签名。彻底关闭需独立 supervisor 进程，或把项目文件/密钥改属非模型用户。详见
`references/red-team-gate-bypass.md`。

## 迁移注意

R6 schema2 上线后，旧 `lane_event.json`（即使有旧 pipe HMAC）被
`lane_event_legacy` 阻断；version 必须为字符串 `"2"`，全部授权字段签名，
重复 JSON key、timestamp aliases、未知字段/错误类型均 fail-closed。
需通过入口控制器重新走 engage → record 流程重新签发，不能手工改 version。
`skills/` 目录因 R2 白名单自动豁免，无需令牌。

## 文件

| 文件 | 说明 |
|---|---|
| `hermes-l15-guard.patch` | git diff（干净上游 `model_tools.py` → 完整守卫版），自包含 |
| `apply-l15-patches.sh` | 一键 apply 脚本 |
| `apply-l15-checked.py` | exact preimage / postimage + Python3.11 AST 验证，未知改动 fail-closed |
| `hermes-l15-schema2-upgrade.patch` | 已知旧 guard → 既有 schema2 postimage |
| `hermes-l15-live-upgrade.patch` | 旧 schema2 postimage → 当前运行时精确版本（仅用于已知历史输入迁移） |
| `hermes-l15-current-guard.patch` | 最新登记上游 clean baseline → 当前运行时守卫版本 |
| `l15-patch-manifest.json` | 已登记历史状态的 SHA-256、全部 patch SHA、当前 schema2 AST fingerprints；后续上游整文件 SHA 不追加 |
| `tests/test_patch_upgrade.py` | 独立 real clone 验证历史与最新基线安装、升级、回滚、幂等及 unknown-custom |
| `verify-patch-replay.sh` | 验证历史 postimage、登记基线与干净 `origin/main` 动态重放（见下） |
| `run-guard-tests.sh` | 一键运行守卫单元 + 集成测试（直接驱动生产代码，见下） |
| `tests/` | 守卫测试源码（`test_guard_unit.py` / `test_guard_integration.py`） |

## 可重放验证

每次重新生成 patch（Hermes 上游更新后）都必须验证它可从干净基线重放，而不是只
`git apply --check` 当前工作树（那会被脏状态误导）。运行：

```bash
python3.11 patches/tests/test_patch_upgrade.py
bash patches/verify-patch-replay.sh [hermes-agent-dir] [baseline-commit]
```

独立 upgrade 测试在真实 clone 验证历史 clean/old/previous-current、登记的 current-clean/current、后续干净 origin/main 安装及重跑幂等；本地编辑仍须 fail-closed 且原字节不变。old 场景同时断言三个 token 函数之外的字节完全保留。
设置 `L15_UPGRADE_RESULTS=/absolute/path/results.json` 可保存实际执行结果。

脚本做 6 项检查：所有 patch 的静态路径/文件范围 → 历史基线重放匹配登记 postimage → 登记上游基线重放匹配登记 postimage → clean `origin/main` 动态重放与 live 文件逐字节一致 → 重放代码语法检查 → 当前 guard 与历史升级链逆向检查及 `--index` 校验。任一失败都必须非零退出；全部通过才输出 `PATCH_REPLAY_OK`。

## 守卫测试

每次修改守卫逻辑（`model_tools.py` 的 R1–R9、拦截工具、写检测正则）后，都必须运行
守卫测试套件，验证生产代码的实际行为（直接 import 真实 `model_tools.py`，非复制）：

```bash
bash patches/run-guard-tests.sh [hermes-agent-dir]
```

测试覆盖：

- 单元测试 `tests/test_guard_unit.py` —— R1 cd-aware 解析、P1-2 内嵌写检测（含关键字
  参数形式）、R2 白名单、R6 HMAC 验签、R7 只读命令判定
- 集成测试 `tests/test_guard_integration.py` —— 完整 `_evaluate_l15_guard()` 判定链：
  红队绕过（自铸/P1-1 脚本间接/P1-2 execute_code 间接）、R7 gap 回归
  （`python3 /tmp/writer.py` 间接写必须拦截）、只读命令放行、令牌校验
  （stale/future/corrupt/unsigned/伪造/非法 route）、home/hermes 豁免

两者全绿才输出 `GUARD_TESTS_OK`。

## 冲突处理

若 Hermes 新版本 `model_tools.py` 变动导致 patch 冲突：

**满足干净 `origin/main` ancestry 且增量 patch 可重建时可安全安装；否则未知版本不自动 apply。`--3way` 只允许在隔离 scratch worktree 内用于维护，不是安装绕过。**
先备份现有 patch、manifest 与目标 `model_tools.py`；不要改写或丢弃既有 `clean`、`old`、`previous_current`、`current_clean` 状态。
若新版本触及 patch 锚点或 AST 契约，人工审核 live runtime 与先前批准 postimage 的完整差异后，再维护增量 patch、patch SHA 与 Python 3.11 AST fingerprints；不要通过登记新整文件 SHA 规避冲突。运行升级测试和 replay 验证。

维护必须保留三条互不混淆的兼容线：历史 guard/schema2 链继续支持登记的旧状态；最新上游 clean baseline 通过独立 current-guard patch 安装；live-upgrade 仅从登记的 exact previous postimage 前进到审核后的 current。新 patch 不得把未知自定义状态加入 allowlist。


1. 检查冲突位置（`git apply --check` 报告）
2. 手动合并冲突的函数：`_resolve_terminal_write_targets`、`_resolve_code_write_targets`、
   `handle_function_call` 中的 guard block、模块级辅助函数（`_HERMES_MANAGED_SUBDIRS`、
   `_VALID_LANE_ROUTES`、`_workflow_guard_secret`、`_lane_event_signable_payload`、
   `_lane_event_signature_valid`、`_target_is_hermes_managed`、`_check_lane_event_token`）
3. 核心逻辑不变：11 工具拦截 + 30+ 写检测 + cd-aware 解析 + 白名单豁免 + fail-closed +
   HMAC 验签

## 版本

- 适用于 Hermes Agent 的 `model_tools.py`
- 初始 patch 基线：`4787e4d56fc8d9265d4c7d3c0fe5accee86b4078`；当前 runtime 通过登记的增量 patch 精确重放，不代表任意上游版本兼容
- 兼容性：Python 3.10+；patch 安装与 AST 指纹验证使用 Python 3.11。后续干净 `origin/main` 仅在 ancestry、目标字节、patch 重建及 AST 检查全部通过时支持；不代表任意上游版本或自定义分支兼容。

Baseline note (English): historical clean installs and postimages remain exact manifest states. Later clean `origin/main` descendants of the recorded current baseline can use the integrity-pinned incremental patch when the runtime file matches HEAD and patch reconstruction plus AST checks pass. No new full-file SHA is required; custom/local edits and incompatible upstream changes still fail closed.
