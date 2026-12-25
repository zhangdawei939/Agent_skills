# Agent_skills

Y7000P 上所有 AI 客户端共用的个人 skill 唯一源：Qoder / Codex / Antigravity（GUI + CLI）/ Claude Code / OpenCode / GitHub Copilot。

来源是 2026-12-25 对 7 个客户端 `skills/` 目录的全量盘点：把同名副本合并成一份（以最新版本为准），第三方安装的 skill 单独标注在 `third_party/`，其余由各家插件机制自管的 skill（gstack、superpowers、内置 `.system`）不纳入。

## 目录

```
skills/               个人 skill 唯一源，改这里
third_party/skills/   第三方 skill 快照（明确不属于个人源，见 third_party/README.md）
install.sh            分发 skills/ 到 7 个客户端目录
check.sh              校验 7 个客户端目录与唯一源是否一致
```

## 客户端目标目录

| 客户端 | 目录 |
| :--- | :--- |
| Qoder | `~/.qoder/skills` |
| Codex | `~/.codex/skills` |
| Antigravity（GUI） | `~/.gemini/config/skills` |
| Antigravity（CLI / agy） | `~/.gemini/antigravity-cli/skills` |
| Claude Code | `~/.claude/skills` |
| OpenCode | `~/.config/opencode/skills` |
| GitHub Copilot | `~/.copilot/skills` |

## 安装 / 同步

```bash
git clone https://github.com/zhangdawei939/Agent_skills.git ~/Agent_skills
cd ~/Agent_skills
./install.sh --dry-run          # 先看会改什么
./install.sh                    # 分发个人 skill（rsync --delete，跳过工具自管目录）
./install.sh --with-third-party # 同时把第三方快照恢复到 OpenCode
./check.sh                      # 校验 7 家是否与唯一源一致
```

`install.sh` 会跳过 `.system`、`.gstack` 等隐藏目录，以及 `gstack` / `gstack-*` / `_gstack-command`（这些由 `~/gstack` 自带安装器维护）。

## 个人 skill（21 个）

| skill | 说明 |
| :--- | :--- |
| `code-review` | 跨客户端代码审查入口（委托 superpowers:requesting-code-review） |
| `feishu-weekly-report` | 汇总遥操 & 数据组个人周报，填入组会周报模板 |
| `getting-started` | 新导入 bot 模板后的角色初始化 |
| `git-commit-message` | 按五节模板写提交说明 |
| `git-worktree` | 跨客户端 worktree 隔离入口 |
| `goal` | 持久目标管理与完成判据 |
| `gpu-device-workloads` | 本地 GPU / CUDA / 渲染需要设备隔离时使用 |
| `improve-codebase-architecture` | 架构改进审计与可视化报告 |
| `layered-technical-explainer` | 隐喻 → 伪代码 → 真代码的三层讲解 |
| `lessonandlearn` | 反思失误并沉淀防复发规则 |
| `p6000-remote-access` | P6000 远程服务器与 Isaac Sim 容器访问 |
| `paper-reading-explainer` | 论文逐段：原文 → 翻译 → 解释 |
| `parallel-agents` | 跨客户端并行多 agent 入口 |
| `plan-review-tiering` | 四级分色实施计划与变更量化规范 |
| `project-init` | 生成 / 更新项目级 AGENTS.md |
| `reduce-system-complexity` | 在保持可观测行为下减少机制复杂度 |
| `retitle` | 重生成并写回会话标题（Qoder Desktop / Antigravity 双分支） |
| `robot-pose-render` | 机器人姿态 / 相机机位离屏渲染预览 |
| `scheduled-automation` | 把可重复任务做成 crontab 定时执行 |
| `simready-asset-delivery` | SimReady 3D 资产分级校验与打标交付 |
| `structure-codebase` | 源码与包结构设计 / 审计 |

## 盘点时的合并处理

- 同名 skill 在多个客户端各有一份：内容一致的直接收一份；有差异的取最新合并版。
  - `plan-review-tiering`：取 Antigravity GUI 目录 2026-12-22 的新版（补了 Checkpoint 人工断点章节）。
  - `retitle`：取 Qoder 目录 2026-12-23 的新版（同时覆盖 Qoder Desktop 与 Antigravity 两条写回分支）。
  - `lessonandlearn`：6 份内容完全一致，收一份。
  - `simready-asset-delivery`：OpenCode 与工作区 `.agents/skills` 两份一致，收一份。
- `skills/` 之外的 skill 目录：
  - `third_party/skills/`：OpenCode 里的办公室套件（`docx` / `excel` / `pdf` / `pptx`）与 `q-flow`，来自插件市场的安装快照。
  - gstack：`~/gstack` 上游仓库 + 各家目录里的符号链接，由 gstack 自己的安装器维护，仓库内不复制。
  - superpowers / 其他插件：各客户端的插件目录管理，不是 `skills/` 下的目录。
  - 内置 `.system` 等隐藏目录：客户端自管。

## 限制

- `skills/` 是全客户端统一分发：即使某客户端缺少对应的内置工具（例如 `retitle` 在 Codex / Claude 下），skill 内部也有「无可用接口则只给建议」的降级分支。
- 第三方快照只记录现状、不会自动跟踪上游更新；`--with-third-party` 默认不执行，避免覆盖插件更新后的新版本。
- gstack 的 `~/gstack` 仓库路径被符号链接引用，本仓库不包含也不迁移它。
