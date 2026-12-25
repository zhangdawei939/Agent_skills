#!/usr/bin/env bash
# 把本仓库的个人 skill 分发到本机所有 AI 客户端的 skills 目录。
# 用法：install.sh [--dry-run] [--with-third-party]
#   --with-third-party  同时把 third_party/skills 同步到 ~/.config/opencode/skills
set -euo pipefail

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
# 工具自管 / 第三方安装的目录，不归本仓库管，同步和清理时一律跳过
EXCLUDES=(
  --exclude='.*'
  --exclude='gstack'
  --exclude='gstack-*'
  --exclude='_gstack-command'
)

DRY=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=(--dry-run) ;;
    --with-third-party) WITH_TP=1 ;;
    *) echo "未知参数：$arg" >&2; exit 2 ;;
  esac
done
WITH_TP="${WITH_TP:-0}"

for t in "${TARGETS[@]}"; do
  mkdir -p "$t"
  rsync -a --delete "${EXCLUDES[@]}" "${DRY[@]}" "$SRC/" "$t/"
  echo "已同步个人 skill -> $t"
done

if [[ "$WITH_TP" == "1" ]]; then
  t="$HOME/.config/opencode/skills"
  rsync -a "${DRY[@]}" "$REPO/third_party/skills/" "$t/"
  echo "已同步第三方 skill 快照 -> $t"
fi
