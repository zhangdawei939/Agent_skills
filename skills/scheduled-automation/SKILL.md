---
name: scheduled-automation
description: 把一个可重复的 agent 任务做成定时执行（系统 crontab + 各家 headless 入口）。当用户要定时跑某个任务、周期检查、或提到 /crontab、/automation 时使用。这是近似实现，不等同于各客户端内置的调度器。
---

# 定时自动化（近似实现）

| 客户端 | 内置能力 | 能否复用 |
| :--- | :--- | :--- |
| Qoder | `/crontab`（定时循环与 cron） | 客户端内置，搬不走 |
| Antigravity | `/automation`（cron sidecar） | 绑定 Antigravity 运行时，搬不走 |
| Codex | 无 | — |

本 skill 用**系统 crontab + 各家 headless CLI** 做跨客户端的近似：

| 客户端 | headless 入口 |
| :--- | :--- |
| Qoder | `qodercli -p "<prompt>"` |
| Antigravity | `agy -p "<prompt>"` |
| Codex | `codex exec "<prompt>"`（CLI 不在 PATH 时用桌面应用自带的 `codex` 二进制） |

## 执行

1. 先确认任务能无交互跑通：手动执行一次 headless 命令，看输出是否是要的结果。这一步没通过就不要写定时。
2. 生成 crontab 行，把完整命令行、日志重定向、工作目录写清楚：

```
# 每天 09:00 检查 X
0 9 * * * cd <项目路径> && <headless 命令> >> <日志路径> 2>&1
```

3. **把要写入的内容完整念给用户确认**，得到同意再写。用 `crontab -l` 读现有内容 → 追加 → 写回；不要用会清空现有条目的写法。
4. 写完 `crontab -l` 复核，并告诉用户怎么删（删哪一行）。

## 约束

- 不改用户已有的 crontab 条目，只追加。
- 定时任务里的 prompt 必须自包含（headless 会话没有上下文）。
- 涉及凭据的命令不要写进 crontab 行；改用环境文件或让任务自己读配置。
- 这是近似：客户端内置调度器能做的事（会话内循环、失败重试、UI 通知）这里都没有。
