---
name: retitle
description: >-
  根据当前会话最新进展自动重新生成并修改会话标题（类似 T3 Code 的 Regenerate Title）。
  当用户输入 /retitle、要求“重新生成标题”“改一下会话名/父会话名”“优化对话标题”时使用。
---

# 会话标题重生成（`/retitle`）

参考 T3 Code 的 `Regenerate Title` 机制：读取目标会话当前主线（忽略已过时的首轮标题），用**极小开销**生成 1 个简短、准确、符合项目命名习惯的新标题，并按运行环境写回：Qoder Desktop 用内置会话改名工具，Antigravity 用本地 `ConversationService`。

## 0. 判断运行环境

- **Qoder Desktop**：MCP 工具目录里有 `mcp__builtin__rename_chat_session`（此时环境变量 `QODER_SESSION_TYPE=app`，且没有 `ANTIGRAVITY_*` 变量）。走下文各节的「Qoder Desktop」分支，**不要**调用 Antigravity 的 curl 接口。
- **Antigravity**：存在 `$ANTIGRAVITY_LS_ADDRESS`。走下文各节的「Antigravity」分支。
- 两者都不满足：告知用户当前客户端没有可用的改名接口，只给出建议标题，不要猜测接口。

## 1. 确定目标会话

### Qoder Desktop

1. 默认改当前会话：调用改名工具时**省略** `sessionId`，不需要先查 ID。
2. 用户指定了其他会话，或在 Side Chat 中说“改父会话”：先调 `mcp__builtin__list_chat_sessions`，取目标条目的 `sessionId` 与 `sessionRef`（Side Chat 的主会话是 `relation=owner` 的那条），两者原样一起传入，不要猜 ID 或 endpoint。

### Antigravity

按优先级选择 `TARGET_ID`：
1. 用户明确指定的会话 ID；
2. 若在 `/btw` 侧边会话中且用户说“改父会话”：先调用 `GetConversation` 查 `$ANTIGRAVITY_CONVERSATION_ID`，取返回中的 `metadata.parentConversationId`（或 `metadata.rootConversationId`）；
3. 默认使用当前会话 `$ANTIGRAVITY_CONVERSATION_ID`。

## 2. 生成新标题（极小模型优先）

- **轻量模式**：若当前上下文较短，直接基于会话摘要/最近 3–5 轮核心任务内联拟定 1 个标题（零额外调用）。
- **省配额模式**（仅 Antigravity）：若主会话上下文很大或明确要求用极小模型，仅把“项目内相邻标题（可选）+ 最近任务摘要（≤ 500 字）”传给 `flash_lite` 子智能体（`Model: "flash_lite"`），让其只返回一行最终标题文本。Qoder Desktop 下没有 `flash_lite` 子智能体，一律内联拟定。

### 标题生成规则
- **反映最新主线**：优先概括**当前正在推进或刚完成的阶段**，不要复述第 1 轮早已过时的开场白。
- **简短精炼**：中文/中英混排控制在 **8–24 字**（或 3–6 个关键词），侧边栏一眼可辨。
- **对齐同项目风格**：可先查一次相邻会话的已有标题前缀（如 `E1.2 π0.5 ...`）。Qoder Desktop 调 `mcp__builtin__list_chat_sessions`（`limit: 10`）看各条的 `title`；Antigravity 调 `ListConversations`（`pageSize: 10`）看同 `projectId` 的标题。
- **禁止废话**：不带引号、句号、“帮我/关于/讨论/阅读/整理”等口语填充词。

## 3. 写回标题

### Qoder Desktop

通过 `mcp_call` 调用 `mcp__builtin__rename_chat_session`（上下文里还没有它的 schema 时先 `mcp_get`）。改当前会话只传标题：

```json
{ "title": "<NEW_TITLE>" }
```

改其他会话时加上第 1 节取到的 `sessionId` 与 `sessionRef`。

- 返回值里的 `previousTitle` 与 `title` 直接用于第 4 节的回复。
- 改名后该会话变为手动标题，自动命名随之停止。
- 调用失败（标题在调用期间被改动、会话已归档、远端设备离线）时不会产生任何修改：如实报告失败原因，不要改用 curl 或其他接口重试。

### Antigravity

仅修改 `annotations.title`，保留其余注释字段不变：

```bash
curl -sS -X POST \
  "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/UpdateConversation" \
  -H "Content-Type: application/json" \
  -H "Connect-Protocol-Version: 1" \
  -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
  -d '{"conversationId": "<TARGET_ID>", "annotations": {"title": "<NEW_TITLE>"}}'
```

> 若沙箱拦截本地 HTTP 请求，仅对该 `curl` 命令提权到沙箱外执行。

## 4. 回复格式

只输出 2–3 行结果，不展开长篇解释：
- 原名称 → 新名称
- 若用户有偏好，提示可直接回复新标题覆盖。
