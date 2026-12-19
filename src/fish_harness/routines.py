"""Built-in routine templates for the desktop 例行任务 page (Hermes Routines parity)."""
from __future__ import annotations

import copy

from .scheduler import CronStore, parse_schedule

TEMPLATES = [
    {
        "id": "daily-brief",
        "name": "每日简报",
        "description": "每天早上汇总工作区变更、最近会话与待办，输出简洁的每日简报。",
        "category": "工作",
        "icon": "sun.max",
        "schedule": "0 9 * * 1-5",
        "mode": "prompt",
        "prompt": "请检查当前工作区的未提交变更、最近会话与待办事项，输出一份简洁的中文每日简报（要点列表，不超过 12 行）。",
        "script": None,
        "deliver": "local",
        "tags": ["每日", "摘要"],
    },
    {
        "id": "weekly-review",
        "name": "每周回顾",
        "description": "周五傍晚回顾本周完成事项、未决问题和下周计划。",
        "category": "工作",
        "icon": "calendar",
        "schedule": "0 17 * * 5",
        "mode": "prompt",
        "prompt": "请回顾本周工作区与最近会话：列出自上次回顾以来完成的事项、未决问题与下周建议，用中文简洁输出。",
        "script": None,
        "deliver": "local",
        "tags": ["每周", "回顾"],
    },
    {
        "id": "repo-health",
        "name": "仓库健康巡检",
        "description": "定期检查 git 状态、未提交变更、未跟踪文件与潜在风险。",
        "category": "工程",
        "icon": "checkmark.shield",
        "schedule": "every 6h",
        "mode": "prompt",
        "prompt": "请检查当前工作区的 git status、未提交 diff 和未跟踪文件，指出意外的变更、缺失的测试或明显的风险，并给出简短结论。",
        "script": None,
        "deliver": "local",
        "tags": ["Git", "巡检"],
    },
    {
        "id": "dependency-watch",
        "name": "依赖与安全提醒",
        "description": "检查依赖清单与锁文件变化，提示需要人工确认的升级。",
        "category": "工程",
        "icon": "shippingbox",
        "schedule": "0 10 * * 1",
        "mode": "prompt",
        "prompt": "请检查项目的依赖清单与锁文件（如 pyproject.toml、package.json、requirements.txt），总结当前依赖状态并指出需要人工确认的升级或安全风险；不要自动修改文件。",
        "script": None,
        "deliver": "local",
        "tags": ["依赖", "安全"],
    },
    {
        "id": "disk-cleanup",
        "name": "磁盘与构建产物清理提醒",
        "description": "每天检查构建缓存与临时产物占用，只给建议不自动删除。",
        "category": "维护",
        "icon": "internaldrive",
        "schedule": "every 24h",
        "mode": "prompt",
        "prompt": "请检查工作区中的构建产物、缓存与临时文件占用（只读检查），列出可安全清理的候选项与建议命令，但不要执行任何删除操作。",
        "script": None,
        "deliver": "local",
        "tags": ["磁盘", "维护"],
    },
    {
        "id": "inbox-digest",
        "name": "收件箱整理",
        "description": "汇总最近的例行任务结果与失败项，形成待处理清单。",
        "category": "工作",
        "icon": "tray",
        "schedule": "every 2h",
        "mode": "prompt",
        "prompt": "请查看最近的例行任务运行记录，汇总成功与失败项，列出需要人工跟进的问题清单。",
        "script": None,
        "deliver": "local",
        "tags": ["收件箱", "汇总"],
    },
]


def list_templates() -> list[dict]:
    return copy.deepcopy(TEMPLATES)


def get_template(template_id: str) -> dict | None:
    for item in TEMPLATES:
        if item["id"] == template_id:
            return copy.deepcopy(item)
    return None


def create_from_template(store: CronStore, template_id: str, *, name: str | None = None,
                         schedule: str | None = None, workdir: str | None = None,
                         deliver: str | None = None) -> dict | None:
    template = get_template(template_id)
    if template is None:
        return None
    parsed = parse_schedule(schedule or template["schedule"])
    return store.create(
        name=str(name or template["name"]),
        prompt=str(template.get("prompt") or ""),
        schedule=parsed,
        script=template.get("script"),
        workdir=workdir,
        deliver=str(deliver or template.get("deliver") or "local"),
    )
