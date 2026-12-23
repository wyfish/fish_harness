# Independent Review Evidence Table — claw-inspired-operator

Migrated from SKILL.md Pitfall 7 (2026-07-28). Real-world evidence from a live project showing why ALL FOUR evidence types are mandatory.

| 场景 | 自报状态 | 独立验证实际 | 审查类型 | 盲区 |
|------|------|------|------|------|
| name[:50] | "8/8完成" | 4/8静默失败 | (a) grep | VARCHAR约束 |
| amount单位 | "返回空正常" | 0产出是万元→亿元bug | (a)(c) 代码阅读 | 数据单位 |
| 进度窗口 | "刷新完成" | 3/8实际完成 | (c) 逻辑分析 | finally覆盖 |
| TSC错误 | "已全部修复" | 残存42个 | (a) grep | 测试文件遗漏 |
| commission_rate | "编译通过" | 运行时值为0 | (a)(b)(c) 全通过 | 仅运行时暴露 |

The 5th row is critical: (a) grep found the code, (b) compile passed, (c) logic looked correct — but the value was 0 at runtime. Without (d) runtime verification, this bug would have shipped.
