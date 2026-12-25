---
name: parallel-agents
description: 跨客户端统一的并行多 agent 入口。当任务能拆成互不依赖的几块、需要第二双眼睛、或要并行调研时使用。实际流程由 superpowers 插件的 dispatching-parallel-agents 提供，各家用自己的 subagent 机制落地。
---

# 并行多 agent（统一入口）

| 客户端 | 内置能力 | 说明 |
| :--- | :--- | :--- |
| Antigravity | `/swarm` | 多会话 + 共享消息板，绑定 Antigravity 运行时，搬不走 |
| Qoder | `/agents` `/subtask` `/peers` + Agent 工具 | 客户端内置 |
| Codex | `side` / `fork` | 客户端内置 |

## 执行

调用 superpowers 插件的 `dispatching-parallel-agents`（`superpowers:dispatching-parallel-agents`），按它拆任务、派发、汇总。

派发时用当前客户端自己的 subagent 机制，不要假设别家的工具名：

- Qoder：Agent 工具
- Antigravity：`invoke_subagent`（`self` 全能力 / `research` 只读）
- Codex：其自身的 subagent 机制

## 约束

- 只并行真正独立的任务；有共享状态或先后依赖的串行做。
- 每个 subagent 的 prompt 必须自包含（它看不到当前对话）。
- 汇总时标明哪些结论是 subagent 报的、哪些是自己复核过的。
