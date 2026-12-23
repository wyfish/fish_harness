"""Real-provider token-meter acceptance: estimate vs prompt_tokens error < 15%.

Usage:
  python3.11 scripts/token_meter_eval.py [--home ~/.fish_harness] [--max-error 0.15]
Requires the configured provider to be reachable (DeepSeek via ~/.fish_harness/.env).
Secrets are resolved by the normal config/env path and never printed.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.context_meter import ContextMeter  # noqa: E402

SYSTEM_PROMPT = (
    "你是 fish_harness 的工程助手，必须遵循以下约束：\n"
    "1. 回答使用中文，代码标识符保留英文。\n"
    "2. 涉及文件修改时必须说明路径、原因和验证方式。\n"
    "3. 优先给出可执行的结论，不要编造未执行的测试结果。\n"
    "4. 对高风险操作（删除、推送、发布）先确认权限边界。\n"
    "5. 上下文压缩后仍需保留用户明确提出的验收标准与约束。\n"
)

TOOLS = [
    {"name": "read_file", "description": "读取工作区中的文件内容，支持起始行与最大行数限制。",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string", "description": "文件相对或绝对路径"},
         "offset": {"type": "integer", "description": "起始行"}, "limit": {"type": "integer"}},
         "required": ["path"]}},
    {"name": "patch", "description": "对已有文件执行精确文本替换并返回 diff 结果。",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string"}, "old_string": {"type": "string"},
         "new_string": {"type": "string"}}, "required": ["path", "old_string", "new_string"]}},
    {"name": "shell", "description": "在权限策略与操作系统沙箱约束下执行 shell 命令并返回输出。",
     "parameters": {"type": "object", "properties": {
         "command": {"type": "string", "description": "要执行的命令"},
         "timeout": {"type": "integer"}}, "required": ["command"]}},
]

_CASES = (
    ("chinese_short", [
        {"role": "user", "content": (
            "请用三句话说明 fish_harness 的上下文压缩事务流程，"
            "并强调 compaction/start 与 compaction/end 之间不能丢失用户约束。")},
    ]),
    ("chinese_long_with_tools", [
        {"role": "user", "content": (
            "我们在维护一个纯标准库 Python 的 agent harness。最近发现 Provider 层只实现了 "
            "OpenAI chat completions，而配置里允许 chat_completions、responses、anthropic_messages "
            "三种 api_mode，导致 Anthropic 与 Responses 请求发到了错误端点。现在需要：\n"
            "第一，按 api_mode 分派协议并补齐流式 usage、图片内容块和 429/5xx 重试；\n"
            "第二，把流式 delta 事件改为瞬时事件，不写入 append-only SessionLog，避免每个 token 都 fsync；\n"
            "第三，修复 macOS Seatbelt 沙箱对 /dev/null 写的拦截，并让 danger-full-access 不受沙箱限制；\n"
            "第四，Windows 上不能顶层导入 fcntl/pty/termios，shell 工具不能写死 /bin/sh；\n"
            "第五，中文 token 估算需要兼容 CJK，且必须计入系统提示词与工具 schema。\n"
            "请给出优先级排序、每项的风险说明和回归测试要点，回答保持在 600 字以内。")},
        {"role": "assistant", "content": (
            "建议按风险与阻塞程度排序：先修 P0（E2E 门禁、Windows 启动、Provider 协议分派、"
            "流式事件落盘、沙箱语义），再补 P1（运行时复用、统一 token 计量、失败语义、会话串行化、"
            "子代理并发、多模态接线），最后做 P2 的安全细节与工程治理。每项都要配回归测试。")},
        {"role": "user", "content": (
            "补充一个约束：所有边界场景必须 fail-closed，不能用放宽测试的方式让它变绿。"
            "另外请估算一下，如果历史里有 40 条中文长消息，每条 120 个汉字，"
            "再加上 3 个工具 schema，默认估算大概是多少 token？")},
    ]),
    ("mixed_cjk_ascii", [
        {"role": "user", "content": (
            "Error log: provider HTTP 429 for /chat/completions; Retry-After=1.2. "
            "同时中文提示词包含大量标点符号、English identifiers like OpenAICompatProvider、"
            "路径 src/fish_harness/providers.py 以及 JSON 片段 {\"api_mode\": \"responses\"}。"
            "请解释指数退避重试、Retry-After 解析和最大重试次数的关系，并给出伪代码。")},
    ]),
)


def compare(estimate: int, actual: int, max_error: float = 0.15) -> dict:
    estimate = int(estimate or 0)
    actual = int(actual or 0)
    if actual <= 0:
        return {"estimate": estimate, "actual": actual, "error": None, "within": False}
    error = abs(estimate - actual) / float(actual)
    return {"estimate": estimate, "actual": actual, "error": round(error, 4),
            "within": bool(error <= max_error)}


def evaluate(provider, meter: ContextMeter, cases=None, max_error: float = 0.15) -> dict:
    cases = cases or _CASES
    rows: list[dict] = []
    for name, history in cases:
        wire_history = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
        response = provider.complete(wire_history, TOOLS)
        usage = response.usage if isinstance(response.usage, dict) else {}
        actual = int(usage.get("prompt_tokens") or 0)
        estimated = int(meter.measure(history, prompt_text=SYSTEM_PROMPT, tools=TOOLS,
                                      provider=type(provider).__name__, model=str(getattr(provider, "model", ""))
                                      ).get("surface_tokens") or 0)
        row = compare(estimated, actual, max_error)
        row["name"] = name
        row["within"] = bool(row["error"] is not None and row["error"] <= max_error)
        rows.append(row)
    errors = [row["error"] for row in rows if row["error"] is not None]
    return {"mode": "live", "max_error_threshold": max_error, "cases": rows,
            "max_error": round(max(errors), 4) if errors else None,
            "provider": type(provider).__name__, "model": str(getattr(provider, "model", "")),
            "passed": bool(rows and all(row["within"] for row in rows))}


def main() -> int:
    parser = argparse.ArgumentParser(description="token meter real-provider acceptance")
    parser.add_argument("--home", default=None)
    parser.add_argument("--max-error", type=float, default=0.15)
    args = parser.parse_args()
    from fish_harness.config import load_config
    from fish_harness.providers import make_provider

    home = pathlib.Path(args.home or (pathlib.Path.home() / ".fish_harness"))
    config = load_config(str(ROOT), home=str(home))
    provider = make_provider(config)
    meter = ContextMeter({"context_window": int(config.get("context_window") or 128000),
                          "context_meter_v2": True})
    try:
        result = evaluate(provider, meter, max_error=args.max_error)
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
