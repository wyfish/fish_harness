# 5 分钟入门指南

## 入口

```text
加载 software-development；由它委派给唯一控制器 claw-inspired-operator。
任务：<需求、范围、验收标准；已有批准也一并提供>
```

`software-development` 是路标，operator 是唯一控制器；`engineering-workflow-router` 负责新任务与全部八条路径恢复。已有充分授权直接采用，不重复索要确认。只有真实缺口、变更、阻塞或 gate 停止才暂停。

## 路径速查

| 工作目标 | 路径 | 合法收尾 |
|---|---|---|
| 明显局部低风险小改 | fast | normal 内联 L1 / 合格 ultra 内联 L0；无独立/dual/final 技能 |
| 可行性与学习 | exploratory | 限时实验与 keep/discard/next；支持显式 no-brief |
| 根因未知，目标诊断 | investigation | 证据、诊断、交接/不变更决定 |
| 只读评估 | audit | scope/evidence/findings/handoff 报告 |
| 有边界的非平凡实现 | lean | 短 spec + plan → 实现 → 1 独立审查 → dual → 独立 final L2+ |
| 宽范围/架构/实质权衡 | full | 已批准 design + plan → 实现 → 2 交叉独立审查 → dual → 独立 final L3+ |
| 已确认 SEV0/SEV1 紧急修复 | hotfix | 先止损授权 → 最窄修复/双审/部署/L4 → 24h 回归义务 |
| 生产 AI 行为变更 | ai_release | eval → safety → data → rollout → L4；保留必要实现门禁 |

按钮改名、单行配置并不天然符合 ultra/fast；实际语义、风险和检查决定资格。TDD 是行为变更默认；豁免需显式适用记录。

## 合约与证据边界

机器真相：`workflow-shared-references/references/route-contracts.json`。按完整条件与优先序 hotfix → ai_release → audit → investigation → exploratory → fast → lean → full 分类；八条路径均由同一 router 恢复。

分阶段检查：`classification` 只判断当前范围/授权，不提前索要未来 spec/plan/eval；`implementation`、`release`、`exit` 消费各自注册证据。Normal fast 内联 L1，合格 ultra 内联 L0；两者都不加载 independent-review、dual-review、final-verification。Lean/full 保留独立审查（1/2 人）、验收+质量 dual-review，以及另行委派的独立 final-verification（L2+/L3+）。

源码写入前遵循 `claw-inspired-operator/SKILL.md` 的 **Tool Guard — Before Modification**：真实 `engage → record`、当前 root/session 授权与失败关闭检查。另行授权的外部 state-only 审查/终验证据写入不授予源码修改权：审查者/验证者保持候选冻结，不 engage/record，不争抢实现者的源码 token。证据写入遭拒即 BLOCKED/NO VERDICT，不换工具绕过或改 guard/platform。绕过 hook 需签名 no-verify waiver；`--force` 不是恢复。本地 token/hash 不证明 native 会话绑定或实际技能加载。

事件、恢复与归档由控制器显式调用本地工具，不是异步自动恢复服务。归档 receipt 绑定已检查证据、digest 和候选谱系；单有 manifest 不等于验收。按需加载下一引用，昂贵公共检查只执行一次并复用新鲜证据；CI 去重复不等于实测 token 账单降幅。

本轮优化候选实施中，待精确候选独立签字；历史分数/测试不代表当前验收。见 `workflow-pack-acceptance-suite/references/last-known-acceptance-status.md` 与 `METHODOLOGY.md`。

## 交付就绪

- **Verify：**冻结当前 GREEN、已接受 package/workspace/cross 证据和真实历史基线；full 保留五个 canonical gate、两位独立审查者、验收/质量 verdict 和独立 L3。独立验证者在 verification.json 提供可重放输入元数据（status INPUTS 不等于已执行），并传入本人真实身份。既有 gate_enforcer.py 使用 `--route full --candidate-root <绝对根> --state-dir <state> --outputs <同一state> --verifier-id <实际验证者> --json`，一次执行 native Green/gates，输出 verification.json、gate-results.json、gate-compliance.json；只有真实结果有效才 COMPLETE。输出只能指向绑定的外部证据或 canonical state，不写源码/其他 state；仍须证据写入就绪。
- **Compliance 绑定：**gate_compliance.py 支持 `--candidate-root <绝对根>` 和可选 `--lane-id`；仅 canonical `<root>/.hermes/state` 可回退根目录。外部 state 不猜 cwd；root/state/route/lane 冲突在执行前失败。单独调用仍执行 native 检查；原生终验已产三报告后，不再仅为重建报告追加 compliance 或 exit-validator。三报告调用只投影本次内存结果，不信磁盘 PASS/cache。
- **Archive：**精确候选 verification PASS 且归档写入就绪后，另次独立 native 重放，并读回准确 record/manifest。每次新调用重新执行，旧 receipt 不能跳过。
- **Commit → release：**要求当前 verification/archive 谱系、明确授权的 Git/index 范围及新鲜高影响 root/session 权限，读回真实 commit ID。Release 另需明确目标/意图、适用 release checks 和终态目标读回。缺权限或 lane event 则对应阶段 BLOCKED；verified/archived 不代表 committed/released。不得通过 guard、token、slim 或 hook 绕过修复就绪。

## 恢复与进阶

- 继续：说明“继续上次任务”。检查候选、授权、mode/waiver、证据新鲜度，回最早未闭合 gate，而不是沿聊天惯性执行。
- 只规划：通过入口说明 Plan-Only，不实现。
- 调试：通过入口说明症状、复现和是否只诊断。
- 审查：通过入口说明只读范围；审计报告不等于修复验收。
- 并行：通过入口请求 `autonomous-multi-agent`；父会话分解/委派/回收/验证，按活动运行时并发与深度执行，不是无人值守持久服务。
- Profile 可发现性/隔离：按 `INSTALL.zh-CN.md` 排查；未获授权不得修改其他 Profile，也不要在聊天中粘贴密钥。

完整说明：`README.zh-CN.md`；安装：`INSTALL.zh-CN.md`。
