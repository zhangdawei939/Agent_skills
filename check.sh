#!/usr/bin/env bash
# 校验各客户端 skills 目录与 skills/ 唯一源是否一致。有漂移则非零退出。
# 用法：check.sh
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO/skills"
TARGETS=(
  "$HOME/.qoder/skills"
  "$HOME/.codex/skills"
  "$HOME/.gemini/config/skills"
  "$HOME/.gemini/antigravity-cli/skills"
  "$HOME/.claude/skills"
  "$HOME/.config/opencode/skills"
  "$HOME/.copilot/skills"
)
COMMON_EXCLUDES=(
  --exclude='.*'
  --exclude='gstack'
  --exclude='gstack-*'
  --exclude='_gstack-command'
)

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
fail=0

for t in "${TARGETS[@]}"; do
  extra=()
  if [[ "$t" == "$HOME/.config/opencode/skills" ]]; then
    # OpenCode 额外保留第三方快照（office / q-flow）
    extra=(--exclude='docx' --exclude='excel' --exclude='pdf' --exclude='pptx' --exclude='q-flow')
  fi
  if diff -rq "${COMMON_EXCLUDES[@]}" "${extra[@]}" "$SRC" "$t" >"$tmp" 2>&1; then
    echo "一致  $t"
  else
    echo "漂移  $t"
    sed 's/^/      /' "$tmp"
    fail=1
  fi
done

exit "$fail"
