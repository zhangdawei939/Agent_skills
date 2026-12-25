# third_party

这里放的是**第三方安装**的 skill 快照，明确不属于个人维护的 `skills/`。只用于备份与恢复，不保证与上游同步，也不由 `install.sh` 默认分发。

## skills/

| 目录 | frontmatter name | 来源 |
| :--- | :--- | :--- |
| `docx` | `office-docx` | Qoder Office 插件（通过插件市场安装后复制到 OpenCode） |
| `excel` | `excel` | Qoder Office 插件 |
| `pdf` | `pdf` | Qoder Office 插件 |
| `pptx` | `office` | Qoder Office 插件（Presentations） |
| `q-flow` | `q-flow` | Qoder 插件市场安装的 qgraphflow skill |

恢复方式：`./install.sh --with-third-party`（只写入 `~/.config/opencode/skills`）。

## 未纳入仓库的第三方 skill

| 名称 | 维护方式 |
| :--- | :--- |
| `gstack` / `gstack-*` / `_gstack-command` | 上游仓库 `~/gstack`（https://github.com/garrytan/gstack.git），各家客户端目录里是指向它的符号链接，由 gstack 自带安装器更新 |
| superpowers 7.1.0 | 各家插件机制（Codex `openai-curated-remote`、Qoder / Antigravity 本地重打包目录） |
| `.system/*`（Codex、OpenCode 等） | 客户端内置，随客户端升级 |
