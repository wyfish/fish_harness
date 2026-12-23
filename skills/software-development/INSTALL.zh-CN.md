# 安装与启用

完整技能包必须作为一个目录安装：

```text
~/.hermes/skills/software-development/
```

必须复制整个目录；只复制单个 `SKILL.md` 会丢失共享引用、模板、脚本和测试。
这是**首次复制命令**，不是可执行 installer、迁移管理器，也没有自动升级/卸载/回滚实现。
先将 `SOURCE` 设置为完整源技能包，将 `TARGET` 设置为明确批准的新目录（通常为上面的路径）。
路径未设置或目标已存在时失败关闭；不要对既有安装重跑无保护的 `rsync`。

```bash
# 先将 SOURCE 与 TARGET 设置为明确批准的绝对路径。
(
  set -eu
  : "${SOURCE:?Set SOURCE to the complete source pack directory}"
  : "${TARGET:?Set TARGET to a new installation directory}"
  case "$SOURCE" in /*) ;; *) echo "SOURCE must be absolute" >&2; exit 1;; esac
  case "$TARGET" in /*) ;; *) echo "TARGET must be absolute" >&2; exit 1;; esac
  test -f "$SOURCE/SKILL.md"
  case "$TARGET" in */) echo "TARGET must not end in /" >&2; exit 1;; esac
  SOURCE_ROOT=$(cd "$SOURCE" && pwd -P)
  if test -e "$TARGET" || test -L "$TARGET"; then
    echo "TARGET already exists; stop and review update/backup steps" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$TARGET")"
  TARGET_PARENT=$(cd "$(dirname "$TARGET")" && pwd -P)
  case "$TARGET_PARENT/$(basename "$TARGET")" in
    "$SOURCE_ROOT"|"$SOURCE_ROOT"/*) echo "TARGET must be outside SOURCE" >&2; exit 1;;
  esac
  mkdir "$TARGET"
  rsync -a "$SOURCE/" "$TARGET/"
)
```

复制失败可能留下不完整的新目标。停止并保留现场检查，选另一个新目录；不能把它算作安装完成。

### 既有安装：备份、替换与回滚边界

原始 `rsync -a` 合并会覆盖本地定制、保留废弃旧文件，且不创建备份。
不能以 `--delete` 代替受管文件所有权。更新前停止该目录的使用者，审查源/目标路径，
把**整个既有目录**（包括 dirty/定制文件）保留到一个尚不存在的备份路径。
备份路径须在同一文件系统（使用 `pack-support.yaml` 要求的 Python 3 检查）。
以下是人工保留路径的重命名，不是 installer 或并发事务；确保其他进程不修改这些路径：

```bash
(
  set -eu
  : "${TARGET:?Set the approved existing installation path}"
  : "${BACKUP:?Set a new absolute backup path on the same filesystem}"
  case "$TARGET" in /*) ;; *) echo "TARGET must be absolute" >&2; exit 1;; esac
  case "$BACKUP" in /*) ;; *) echo "BACKUP must be absolute" >&2; exit 1;; esac
  case "$TARGET" in */) echo "TARGET must not end in /" >&2; exit 1;; esac
  case "$BACKUP" in */) echo "BACKUP must not end in /" >&2; exit 1;; esac
  test -d "$TARGET"
  test ! -L "$TARGET"
  test ! -e "$BACKUP"
  test ! -L "$BACKUP"
  test -d "$(dirname "$BACKUP")"
  python3 -B -c 'import os, sys; sys.exit(0 if os.stat(sys.argv[1]).st_dev == os.stat(sys.argv[2]).st_dev else 1)' "$TARGET" "$(dirname "$BACKUP")"
  mv "$TARGET" "$BACKUP"
)
```

随后对已不存在的 `TARGET` 使用首次复制命令。新目标只含新源文件，不残留旧受管文件。
人工比对备份；不承诺自动合并定制。核验完成前保留备份。
回滚时先停止目录使用者，把任何新/不完整的 `TARGET` 移至另一个尚不存在的隔离路径，
确认 `TARGET` 不存在，再执行 `mv "$BACKUP" "$TARGET"` 恢复。
不要删除备份或未知/定制文件。当前没有受控历史升级/卸载矩阵。

## 统一运行入口

首先加载根技能：

```text
skill_view(name="software-development")
```

根技能会立即委派给唯一执行控制器 `claw-inspired-operator`。不要把 helper
或某条 lane 当成并列入口。

八条路径为 `fast`、`exploratory`、`investigation`、`lean`、`full`、
`hotfix`、`ai_release` 和 `audit`。阶段/门禁以
`workflow-shared-references/references/route-contracts.json` 为机器真相，而不是本安装说明。
Lean/full 保留 1/2 名独立审查者、验收/质量 dual-review 与另行委派的独立 final
（L2+/L3+）。独立审查包括验收行号映射、编译/构建、逻辑与真实运行证据。
Fast 内联验证；诊断/审计/实验按各自注册的报告/closeout 边界收尾。

## 预期清单

当前共有67个技能，其中包括根入口 `software-development` 和
`workflow-shared-references`。后者是真实技能，也是共享规范的唯一所有者，但
不是执行控制器。

运行时支持以 `pack-support.yaml` 为准：最低Python 3.10；维护中的CI定义
覆盖Python 3.10–3.13、Ubuntu与macOS。在精确候选获得托管CI结果之前，
这些只是工程目标，不是已发布兼容性证明。

本文不再维护第二份容易漂移的手工技能列表。请用以下命令核验实际清单：

```bash
cd ~/.hermes/skills/software-development
./scripts/run-pack-audit.sh
```

本地审计入口已经包含引用、模板一致性和完整Pack pytest；同一次核验不要重复执行。

## Pack维护者pre-commit hook（建议）

仅在批准维护该clone时安装；路径写入/绕过hook都需要当前root/session授权与
控制器规定的签名no-verify waiver（≤60分钟），不能因“维护”而默认绕过。
执行前按需查阅 `workflow-shared-references/references/anti-fabrication-enforcement.md`。

```bash
cd ~/.hermes/skills/software-development
cp scripts/pre-commit-hook.sh .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

hook调用owning `scripts/run-pack-audit.sh`，失败阻断提交；它不代替托管CI或独立final。

## 首次运行验证

1. 加载 `software-development`。
2. 提交一个有边界、非平凡的软件任务。
3. 确认根技能委派给 `claw-inspired-operator`。
4. 确认输出明确的 route 和下一道 gate。
5. 确认行为变更任务声明TDD状态。
6. 对Lean/Full，确认Independent Review先于Dual Review和Final Verification。

owning audit 已包含多Agent辅助验证；同一次审计不再重复执行。辅助验证不会创建Agent。
真实Agent能力声明必须附带目标Hermes环境中已完成、绑定候选的 `delegate_task` 证据。
安装/可发现不证明 native enforcement 已启用。

## 法律与发布文件

可分发副本必须包含：

- `LICENSE`
- `NOTICE`
- `THIRD_PARTY_NOTICES.md`
- `CHANGELOG.md`
- 发布校验和/签名记录

任何第三方改编材料在没有核验上游版本和许可证前，都阻断公开或商业发布。

## 隔离Profile

当 `isolation_mode=clean` 导致新安装的全局技能不可见时，加载
`profile-skill-sync` 并按其流程同步。没有明确授权时，不得修改其他Profile。

## 故障排查

如果技能不可发现：

- 确认 `~/.hermes/skills/software-development/SKILL.md` 存在；
- 确认每个子技能的YAML frontmatter有效；
- 运行上述引用、模板和pack审计；
- 刷新会缓存skill discovery的客户端；
- 隔离Profile使用 `profile-skill-sync`。

区分完整目录复制、技能可发现/加载、审计结果与首次任务路由。根技能已加载、任务输出明确
route/下一gate，只证明该次请求；native控制已启用/强制需另有实际运行证据。
