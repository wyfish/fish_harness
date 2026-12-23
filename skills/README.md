# Project skills (管理机制)

本目录是 fish_harness 项目的**项目级技能库**：后续下载、安装、创建的所有 skill 统一放在这里。
运行时 `SkillLibrary` 按优先级查找：`<cwd>/skills` → `<cwd>/.fish_harness/skills` → `~/.fish_harness/skills`（项目级遮蔽用户级）。当 `<cwd>/skills` 存在时，`SkillLibrary.save()` 默认写入此目录。

## 目录约定

- 每个 skill：`skills/<name>/SKILL.md`（YAML frontmatter：`name`/`description`，可选 `version` 等；正文即技能说明）。
- 技能包（pack）：`skills/<pack>/SKILL.md` + `skills/<pack>/<skill>/SKILL.md`（如 `skills/software-development/`）。
- `registry.json`：机器可读注册表（packs / skills / 来源 / 版本 / sha256）。由管理工具维护，不手改。
- `INDEX.md`：生成的索引（按独立 skill 与 pack 分组）。
- `.hub/lock.json`：SkillHub 安装账本（仅本地元数据）。

## 管理命令

推荐使用脚本（等价于 `fish skills --project ...`）：

```bash
python3.11 scripts/manage_skills.py list
python3.11 scripts/manage_skills.py create my-skill --description "一句话说明" --body "正文"
python3.11 scripts/manage_skills.py install ./skill.zip            # 本地目录/zip、git URL、http(s) zip/SKILL.md
python3.11 scripts/manage_skills.py install <url> --force          # 覆盖已存在
python3.11 scripts/manage_skills.py sync-pack <dir> <name> --force # 整包同步（排除 .git/.hermes/.state 等）
python3.11 scripts/manage_skills.py verify                         # frontmatter/重名/敏感文件/注册表一致性
python3.11 scripts/manage_skills.py index                          # 重建 INDEX.md
python3.11 scripts/manage_skills.py remove my-skill [--force]
```

`fish skills --project <action>` 支持 list/create/install/uninstall/audit/verify/index 等（需要已安装 `fish` 入口）。

## 安全与约束

- 安装（install）复用 `SkillHub` 安全校验：拒绝路径穿越/符号链接/私钥材料/超大文件（单文件 ≤2MB、总计 ≤5MB、≤200 文件）。
- `verify` 检查：非法 name、缺少 description、重名、符号链接、`.env`/`.pem`/`.key`/`.p12`、私钥块、注册表指向缺失文件。
- 删除 pack 根目录或 pack 内子技能需 `--force`。

## 追加（r83）

- `verify --hashes`：同时比对 registry 中每个 skill 的 SKILL.md sha256 与 pack tree sha256（`python3.11 scripts/manage_skills.py verify --hashes` / `fish skills --project verify --hashes`）；eval_gate 已内置该检查。

## 追加（r84）

- `verify --strict`：未登记（磁盘存在但 registry 缺失）的技能也判失败。
- `sync-pack --dry-run` / `diff_pack`：先看 added/removed/changed/unchanged 差异再写入；`update <pack|skill>` 按 registry 的 `source_path` 重新同步/重装。
- `index_text` 在字符预算内压缩 pack 成员列表并以 `+N more` 标注，不再把后面的技能直接截掉。
