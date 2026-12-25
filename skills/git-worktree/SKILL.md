---
name: git-worktree
description: 跨客户端统一的 git worktree 隔离入口。当用户要开隔离工作区、并行做多个特性、或不想污染当前检出时使用。实际流程由 superpowers 插件的 using-git-worktrees 提供。
---

# git worktree（统一入口）

| 客户端 | 内置能力 |
| :--- | :--- |
| Codex | `worktree` / `worktree-prompt` 命令 |
| Qoder | CLI `--worktree [name]` |
| Antigravity | 无 |

## 执行

调用 superpowers 插件的 `using-git-worktrees`（`superpowers:using-git-worktrees`）。

7.1.0 起它会校验新 worktree 的基线提交，防止未推送的本地提交被丢掉；用客户端原生 worktree 工具时也要按它的校验步骤走。

插件不可用时的最小流程：`git worktree add <path> -b <branch>` → 在新 worktree 里工作 → 完成后按需 `git worktree remove`。创建前确认目录已被 `.gitignore` 忽略。
