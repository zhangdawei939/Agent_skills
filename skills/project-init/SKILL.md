---
name: project-init
description: 分析项目并生成或更新项目级上下文文件 AGENTS.md。当用户说 /init、要初始化项目上下文、让 agent 了解这个项目、或项目结构变了需要刷新说明时使用。
---

# 项目初始化（统一入口）

| 客户端 | 内置能力 |
| :--- | :--- |
| Qoder | `/init`（分析项目并生成定制上下文文件） |
| Codex | `init` 命令 |
| Antigravity | 无 |

## 执行

1. 读项目现状：`README*`、构建清单（`pyproject.toml`、`package.json`、`CMakeLists.txt` 等）、CI 配置、两层目录树、现有 `AGENTS.md` / `GEMINI.md` / `CLAUDE.md`。
2. 生成或更新**项目根 `AGENTS.md`** —— 三家都读这个文件名（Antigravity 同时读 `GEMINI.md` 与 `AGENTS.md`），所以只维护这一份，不要每家各写一份。
3. 只写"读代码看不出来"的东西：
   - 项目是什么、边界在哪
   - 构建 / 测试 / 跑起来的真实命令（从清单与 CI 里抄，不要臆造）
   - 目录结构里容易走错的地方
   - 已知的坑与约定
4. 已有 `AGENTS.md` 时做增量更新，不整体重写；改动前给用户看 diff。

## 约束

- 不复制 README 内容，不写能从代码直接看出的实现细节。
- 命令必须来自清单或 CI；不确定的标"未验证"，不要编。
- 控制在 100 行内；超了说明该拆到 `docs/`。
