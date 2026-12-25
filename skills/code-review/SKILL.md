---
name: code-review
description: 跨客户端统一的代码审查入口。当用户要 review 改动、合并前检查、审查某个 commit 或当前分支时使用。实际审查流程由 superpowers 插件的 requesting-code-review 提供，本 skill 只做稳定入口与各家内置命令的对照。
---

# 代码审查（统一入口）

各家客户端的内置审查命令互不相通，且都是客户端硬编码功能，无法搬移：

| 客户端 | 内置命令 | 形态 |
| :--- | :--- | :--- |
| Qoder | `/review` | 客户端内置，审 commit |
| Codex | `review-mode` / `autoreview`；CLI 另有 `codex review` | 客户端内置 |
| Antigravity | 无 | — |

本 skill 提供三家都认的入口，不重复实现审查流程。

## 执行

1. 调用 superpowers 插件的 `requesting-code-review`（三家均显示为 `superpowers:requesting-code-review`），按它的流程走。
2. 插件不可用时按最小流程做：
   - 定基线：`git merge-base origin/main HEAD`（无远端时用 `HEAD~1`）
   - 取改动：`git diff <base>...HEAD`
   - 按 Important / Minor 分级列问题，每条给 `文件:行号` 与可执行修法
   - 无法确认的点标"未验证"，不要编造

## 约束

- 只审本次改动；范围外问题单独列，不混进结论。
- 结论要给"能否合并"的判断，不只是问题清单。
