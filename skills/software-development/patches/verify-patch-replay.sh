#!/usr/bin/env bash
# verify-patch-replay.sh — 验证历史补丁链、登记基线和 clean origin/main
# 的 current-guard 安装；动态上游结果必须与 live model_tools.py 逐字节一致。
#
# 用法:
#   bash patches/verify-patch-replay.sh [hermes-agent-dir] [baseline-commit]
#
# 默认:
#   hermes-agent-dir = $HOME/.hermes/hermes-agent
#   baseline-commit  = 4787e4d56fc8d9265d4c7d3c0fe5accee86b4078  (当前 Hermes HEAD，未打 L1.5 补丁的基线)
#
# 注意: 每次 Hermes 上游更新后，baseline-commit 需重新确定（即「未打 L1.5 补丁
#       的最近一个上游 commit」），并重新生成 patch。本脚本验证的是「从该基线
#       重放后 == 当前完整版」。
#
# 检查项:
#   1. 静态质量   — 无本地绝对路径泄漏；仅涉及 model_tools.py 一个文件
#   2. 历史重放   — 干净 clone + 历史基线，结果与登记的 historical postimage 一致
#   3. 当前上游   — 登记基线重放 + clean origin/main 动态重放；后者与 live 文件一致
#   4. 语法检查   — 重放后的代码 py_compile 通过
#   5. 逆向可移除 — git apply --reverse --check 通过（证明 patch 是完整差异，无遗漏）
#   6. index 校验 — git apply --index --check 通过（index blob hash 与 patch 声明一致）
set -euo pipefail

HERMES_DIR="${1:-$HOME/.hermes/hermes-agent}"
BASELINE="${2:-4787e4d56fc8d9265d4c7d3c0fe5accee86b4078}"
PATCH_DIR="$(cd "$(dirname "$0")" && pwd -P)"
PATCH="$PATCH_DIR/hermes-l15-guard.patch"
SCHEMA_PATCH="$PATCH_DIR/hermes-l15-schema2-upgrade.patch"
LIVE_PATCH="$PATCH_DIR/hermes-l15-live-upgrade.patch"
CURRENT_PATCH="$PATCH_DIR/hermes-l15-current-guard.patch"
MANIFEST="$PATCH_DIR/l15-patch-manifest.json"

fail() { echo "FAIL: $*" >&2; exit 1; }
ok()   { echo "OK: $*"; }

[ -d "$HERMES_DIR" ] || fail "hermes-agent dir missing: $HERMES_DIR"
[ -f "$PATCH" ]        || fail "patch missing: $PATCH"
git -C "$HERMES_DIR" rev-parse --git-dir >/dev/null 2>&1 || fail "not a git repo: $HERMES_DIR"

# 选一个可用的 python 做语法检查
PY=""
for c in "${L15_PYTHON:-python3.11}"; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done

[ -n "$PY" ] || fail "Python 3.11 required (or set L15_PYTHON)"
[ -f "$MANIFEST" ] || fail "manifest missing: $MANIFEST"
CURRENT_BASELINE="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["current_baseline_commit"])' "$MANIFEST")"
EXPECTED_CURRENT="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["states"]["current"])' "$MANIFEST")"
SCRATCH="${L15_PATCH_SCRATCH:-$HOME/.hermes/cache/scratch}"
[ -d "$SCRATCH" ] || fail "scratch dir missing: $SCRATCH"
TMP="$(mktemp -d "$SCRATCH/l15-replay.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

echo "== 1. 静态质量 =="
for p in "$PATCH" "$SCHEMA_PATCH" "$LIVE_PATCH" "$CURRENT_PATCH"; do
  [ -f "$p" ] || fail "patch missing: $p"
  if grep -qE '/Users/|/home/[A-Za-z]|/private/' "$p"; then
    fail "patch 含本地绝对路径泄漏: $p"
  fi
  n_files="$(grep -cE '^diff --git ' "$p" || true)"
  [ "$n_files" = "1" ] || fail "$(basename "$p") 涉及 $n_files 个文件（应为 1）"
done
ok "四个补丁均无本机路径泄漏，且各自仅涉及 model_tools.py"

echo "== 2. 历史隔离重放（干净 clone + 基线 ${BASELINE}）=="
git clone -q --local "$HERMES_DIR" "$TMP/replay"
cd "$TMP/replay"
git checkout -q "$BASELINE" || fail "无法 checkout 基线 $BASELINE"
bash "$PATCH_DIR/apply-l15-patches.sh" "$TMP/replay" || fail "checked installer 失败"
ACTUAL_CURRENT="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' model_tools.py)"
[ "$ACTUAL_CURRENT" = "$EXPECTED_CURRENT" ] || fail "历史基线重放结果与登记 postimage 不一致"
ok "旧基线升级结果匹配登记 historical postimage"

echo "== 3a. 登记上游基线重放 =="
git clone -q --local "$HERMES_DIR" "$TMP/replay-current"
git -C "$TMP/replay-current" checkout -q "$CURRENT_BASELINE" \
  || fail "无法 checkout 最新基线 $CURRENT_BASELINE"
bash "$PATCH_DIR/apply-l15-patches.sh" "$TMP/replay-current" \
  || fail "最新基线 checked installer 失败"
ACTUAL_CURRENT="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TMP/replay-current/model_tools.py")"
[ "$ACTUAL_CURRENT" = "$EXPECTED_CURRENT" ] || fail "登记基线重放结果与登记 postimage 不一致"
ok "登记上游基线重放结果匹配登记 historical postimage"

echo "== 3b. clean origin/main 动态重放 =="
git clone -q --local "$HERMES_DIR" "$TMP/replay-upstream"
git -C "$TMP/replay-upstream" checkout -q refs/remotes/origin/main \
  || fail "无法 checkout refs/remotes/origin/main"
bash "$PATCH_DIR/apply-l15-patches.sh" "$TMP/replay-upstream" \
  || fail "clean origin/main checked installer 失败"
diff -q "$TMP/replay-upstream/model_tools.py" "$HERMES_DIR/model_tools.py" >/dev/null \
  || fail "live model_tools.py 不等于 clean origin/main + approved patch"
ok "clean origin/main 动态 postimage 与 live model_tools.py 逐字节一致"

echo "== 3. 语法检查 =="
if ! "$PY" -m py_compile "$TMP/replay/model_tools.py"; then
  fail "旧基线重放语法检查失败"
fi
if ! "$PY" -m py_compile "$TMP/replay-current/model_tools.py"; then
  fail "最新基线重放语法检查失败"
fi
if ! "$PY" -m py_compile "$TMP/replay-upstream/model_tools.py"; then
  fail "clean origin/main 重放语法检查失败"
fi
ok "三个历史/当前重放代码均通过 py_compile"

echo "== 4. 逆向可移除 =="
cd "$TMP/replay-current"
if ! git apply --reverse --check "$CURRENT_PATCH"; then
  fail "current-guard reverse check 失败"
fi
if ! git apply --reverse "$CURRENT_PATCH"; then
  fail "无法逆向移除 current-guard patch"
fi
if ! git diff --quiet "$CURRENT_BASELINE" -- model_tools.py; then
  fail "current-guard reverse 未恢复最新干净基线"
fi
ok "current-guard reverse check 通过"
if ! git apply --index --check "$CURRENT_PATCH"; then
  fail "current-guard patch --index check 失败"
fi
cd "$TMP/replay-upstream"
if ! git apply --reverse --check "$CURRENT_PATCH"; then
  fail "origin/main current-guard reverse check 失败"
fi
if ! git apply --reverse "$CURRENT_PATCH"; then
  fail "无法逆向移除 origin/main current-guard patch"
fi
if ! git diff --quiet HEAD -- model_tools.py; then
  fail "origin/main current-guard reverse 未恢复干净 HEAD"
fi
ok "origin/main current-guard reverse check 通过"
cd "$TMP/replay"
if ! git apply --reverse --check "$LIVE_PATCH"; then
  fail "live-upgrade patch reverse check 失败"
fi
ok "live-upgrade reverse check 通过"
if ! git apply --reverse "$LIVE_PATCH"; then
  fail "无法逆向移除 live-upgrade patch"
fi
if ! git apply --reverse --check "$PATCH"; then
  fail "guard patch reverse check 失败"
fi
ok "guard reverse check 通过（完整差异，无遗漏）"

echo "== 5. index blob 校验 =="
cd "$TMP/replay"
git checkout -q "$BASELINE" -- model_tools.py
if ! git apply --index --check "$PATCH"; then
  fail "guard patch --index check 失败"
fi
git apply --index "$PATCH"
if ! git apply --index --check "$LIVE_PATCH"; then
  fail "live-upgrade patch --index check 失败"
fi
ok "两阶段安装链均可在 --index 模式应用"

echo ""
echo "PATCH_REPLAY_OK — 所有检查通过"
