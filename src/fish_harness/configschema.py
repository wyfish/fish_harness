"""Typed configuration schema for the desktop Config page (Hermes-style, 中文界面)."""
from __future__ import annotations

from . import settings
from .config import DEFAULTS
from .context import resolve_context_window

GROUPS = [
    {
        "id": "model",
        "title": "模型与上下文",
        "description": "默认模型、提供商选择、上下文窗口与压缩阈值。",
        "fields": [
            ("model", "默认模型", "发送给当前提供商的模型 ID。", "text", ""),
            ("provider", "提供商", "提供商标识：mock、echo、openai 或已配置的提供商名称。", "text", ""),
            ("show_reasoning", "显示思考过程",
             "在对话消息中显示模型返回的思考过程；默认关闭，只显示最终结果。", "bool", False),
            ("context_window", "上下文窗口", "模型上下文窗口大小（tokens）；目录已知模型会覆盖该值。",
             "number", 128000),
            ("effective_context_window", "有效窗口上限",
             "压缩阈值使用的窗口上限；0 表示不设上限（适合 1M 上下文模型）。", "number", 0),
            ("auto_compact_threshold", "自动压缩阈值",
             "估算 tokens 达到窗口的比例时自动压缩。", "number", 0.8),
            ("compaction_min_reduction", "最小压缩收益",
             "压缩后 token 减少比例低于该值视为抖动（thrashing）。", "number", 0.10),
            ("context_tail_ratio", "尾部保留比例",
             "按窗口比例原样保留的最近对话尾部。", "number", 0.25),
            ("repo_map_tokens", "仓库地图 token 预算",
             "提示词中 Python 符号地图的 token 预算；0 表示关闭。", "number", 400),
            ("include_git_status", "注入 git 状态",
             "在会话启动与压缩边界注入最新的 git status 快照。", "bool", True),
            ("memory_refresh_on_compact", "压缩时刷新记忆",
             "压缩边界重建提示词时从磁盘重新加载 MEMORY.md / USER.md。", "bool", True),
            ("dynamic_token_accounting", "真实 token 统计",
             "优先使用 provider 返回的 prompt usage 驱动压缩触发，字符估算仅作回退。", "bool", True),
            ("typed_summary_input", "类型化摘要输入",
             "摘要时保留 user/assistant/tool 真实角色，防止工具输出伪造用户指令。", "bool", True),
            ("context_checkpoint_before_compress", "压缩前检查点",
             "每次破坏性压缩前保存历史检查点，可审计与回滚。", "bool", True),
            ("context_checkpoint_required", "检查点失败即拒绝压缩",
             "开启后检查点写入失败将阻止压缩（fail-closed）。", "bool", False),
            ("context_degraded_fallback", "允许降级摘要",
             "显式允许摘要模型失败或截断时使用确定性/截断摘要并标记 degraded；默认关闭以保持历史保真。", "bool", False),
            ("idle_compaction_seconds", "空闲压缩阈值（秒）",
             "会话空闲超过该秒数后，下个回合开始前按较低水位触发压缩；0 表示关闭。", "number", 0),
            ("summary_timeout_seconds", "摘要超时（秒）",
             "单次摘要模型调用的超时；超时后切换备用路由或确定性回退。", "number", 90),
            ("context_references", "展开 @ 引用",
             "将 @file/@folder/@image/@link 引用展开为受限上下文块（敏感路径与内网链接会被拦截）。", "bool", True),
            ("context_reference_max_chars", "单引用字符上限",
             "单个 @ 引用展开的最大字符数。", "number", 20000),
            ("model_switch_compaction", "模型切换自动压缩",
             "切换目标模型时按目标上下文容量预先压缩历史。", "bool", False),
            ("cache_aligned_summary", "缓存对齐摘要",
             "摘要调用回放当前系统提示词与历史前缀以复用 provider KV cache。", "bool", False),
        ],
    },
    {
        "id": "compaction",
        "title": "上下文压缩",
        "description": "摘要长度限制、每回合压缩次数与聚焦压缩指令。",
        "fields": [
            ("max_summary_chars", "摘要最大字符数", "生成摘要的硬性上限。", "number", 6000),
            ("max_input_chars", "摘要输入最大字符数",
             "发送给摘要模型的对话记录字符数；失败时减半重试一次。", "number", 24000),
            ("max_compactions_per_turn", "每回合最大压缩次数",
             "单个回合内允许自动压缩的次数。", "number", 1),
            ("compact_instructions", "压缩指令",
             "附加到每次压缩提示词的指令（类似 CLAUDE.md 的 Compact Instructions）。",
             "textarea", ""),
            ("protect_skill_outputs", "保护技能正文",
             "裁剪旧工具输出时保留 skill_view 正文，并在摘要中加入重新加载提示。", "bool", True),
            ("post_tool_prune", "工具后裁剪",
             "工具结果返回后若达到阈值，先执行无摘要的裁剪（保留恢复指针）。", "bool", True),
            ("post_tool_prune_threshold", "工具后裁剪阈值",
             "估算占用达到窗口比例时触发工具输出裁剪。", "number", 0.75),
            ("prune_head_chars", "裁剪保留头部字符", "旧工具输出裁剪保留的头部字符数（0=默认160）。", "number", 0),
            ("prune_tail_chars", "裁剪保留尾部字符", "旧工具输出裁剪保留的尾部字符数（0=不保留尾部）。", "number", 0),
            ("summary_fallback_to_main", "摘要回退主路由",
             "专用摘要路由失败时回退到主对话 provider。", "bool", True),
        ],
    },
    {
        "id": "memory",
        "title": "记忆与技能",
        "description": "记忆预算与技能整理器（curator）生命周期。",
        "fields": [
            ("memory_budgets.memory", "记忆预算（字符）", "MEMORY.md 条目的字符预算。", "number", 2200),
            ("memory_budgets.user", "用户画像预算（字符）", "USER.md 条目的字符预算。", "number", 1375),
            ("curator.stale_after_days", "过期天数", "技能闲置超过该天数后标记为过期。",
             "number", 14),
            ("curator.archive_after_days", "归档天数",
             "技能闲置超过该天数后归档（可恢复）。", "number", 30),
            ("curator.interval_hours", "整理间隔（小时）",
             "两次技能整理器运行之间的最小间隔小时数。", "number", 168),
        ],
    },
    {
        "id": "tools",
        "title": "工具与安全",
        "description": "权限、循环上限与工具输出处理。",
        "fields": [
            ("permission_mode", "权限模式", "默认写入权限策略。", "select",
             "workspace-write", ["read-only", "workspace-write", "danger-full-access"]),
            ("approval_policy", "审批策略", "何时需要人工审批。", "select",
             "on-request", ["on-request", "auto", "never"]),
            ("max_steps", "最大步数", "单个回合内模型最多执行的步数。", "number", 50),
            ("max_output_chars", "输出最大字符数", "工具输出硬截断上限。", "number", 12000),
            ("spill_tool_outputs", "大输出落盘", "将较大的成功输出写入 artifact 文件。",
             "bool", True),
            ("artifact_threshold_chars", "落盘阈值（字符）",
             "工具输出超过该大小时落盘为 artifact。", "number", 8000),
            ("artifact_head_chars", "落盘保留头部字符数", "输出落盘时内联保留的头部长度。",
             "number", 1500),
        ],
    },
    {
        "id": "agent",
        "title": "智能体与委派",
        "description": "子智能体并发与嵌套限制。",
        "fields": [
            ("max_spawn_depth", "最大委派深度", "嵌套委派的最大层级。", "number", 3),
            ("max_parallel_subagents", "最大并行子智能体数", "并发子智能体工作线程数。", "number", 8),
        ],
    },
]

_MISSING = object()


def _default_for(key: str, fallback):
    value = settings.dotted_get(DEFAULTS, key, _MISSING)
    return fallback if value is _MISSING else value


def build_config_schema(raw_values: dict | None, effective_values: dict | None) -> dict:
    raw = raw_values or {}
    effective = effective_values or {}
    groups = []
    for group in GROUPS:
        fields = []
        for spec in group["fields"]:
            key, label, description, field_type, default = spec[:5]
            options = spec[5] if len(spec) > 5 else None
            fallback = _default_for(key, default)
            value = settings.dotted_get(effective, key, fallback)
            present = settings.dotted_get(raw, key, _MISSING) is not _MISSING
            field = {
                "key": key,
                "label": label,
                "description": description,
                "type": field_type,
                "default": fallback,
                "value": value,
                "modified": bool(present),
                "group": group["id"],
            }
            if options is not None:
                field["options"] = options
            fields.append(field)
        groups.append({"id": group["id"], "title": group["title"],
                       "description": group["description"], "fields": fields})
    resolved_window = resolve_context_window(effective)
    return {
        "groups": groups,
        "values": raw,
        "effective": {
            "context_window": resolved_window,
            "model": effective.get("model"),
            "provider": effective.get("provider"),
            "permission_mode": effective.get("permission_mode"),
            "approval_policy": effective.get("approval_policy"),
        },
    }
