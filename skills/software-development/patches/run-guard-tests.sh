#!/usr/bin/env bash
# run-guard-tests.sh — 运行 L1.5 守卫的单元 + 集成测试（直接驱动生产代码）。
#
# 用法:
#   bash patches/run-guard-tests.sh [hermes-agent-dir]
#
# 默认:
#   hermes-agent-dir = $HOME/.hermes/hermes-agent
#
# 测试文件位于 patches/tests/，通过 HERMES_AGENT_DIR 环境变量定位生产
# model_tools.py，从而直接驱动真实守卫函数（非复制胶水）。集成测试含
# R7 gap 回归（python3 /tmp/writer.py 间接写必须拦截）与关键字参数
# write_file/patch/open 检测回归。
set -euo pipefail

HERMES_DIR="${1:-$HOME/.hermes/hermes-agent}"
TESTS_DIR="$(cd "$(dirname "$0")" && pwd -P)/tests"

fail() { echo "FAIL: $*" >&2; exit 1; }

[ -d "$HERMES_DIR" ]          || fail "hermes-agent dir missing: $HERMES_DIR"
[ -f "$HERMES_DIR/model_tools.py" ] || fail "model_tools.py missing under: $HERMES_DIR"

# 选一个能 import model_tools 的 python（优先 hermes-agent 自带 venv）。
PY=""
for c in "$HERMES_DIR/venv/bin/python3" python3 python3.11; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -n "$PY" ] || fail "no python found"

export HERMES_AGENT_DIR="$HERMES_DIR"

echo "== 1. 单元测试（辅助函数: R1/R2/R6/R7/P1-2）=="
"$PY" "$TESTS_DIR/test_guard_unit.py"

echo ""
echo "== 2. 集成测试（完整判定链 + R7 gap 回归 + 关键字参数）=="
"$PY" "$TESTS_DIR/test_guard_integration.py"

echo ""
echo "GUARD_TESTS_OK — 全部通过"
