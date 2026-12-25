---
name: p6000-remote-access
description: Connect to and run Isaac Sim / GPU workloads on the remote P6000 server (192.168.10.201) via SSH alias `xynova` and container `p6000-isaacsim-zhangdawei`. Use whenever a task requires running, profiling, syncing, or inspecting code on P6000.
---

# P6000 远端访问与 Isaac Sim 容器操作规范

## 1. 连接参数（已配置免密）

- **SSH 别名**：`xynova`（配置位于 `~/.ssh/config`，切勿再用 `zdw@192.168.10.201`、`gewenhao@192.168.10.201` 或 `xynova@192.168.10.201`）
  - `HostName`: `192.168.10.201`（主机名 `gpu-p6000.xynova.tech`）
  - `User`: `zhangdawei`
  - `IdentityFile`: `~/.ssh/id_ed25519`
- **GPU**：`NVIDIA RTX PRO 6000 Blackwell Server Edition`
- **个人 Isaac Sim 容器**：`p6000-isaacsim-zhangdawei`
  - 容器内默认工作目录：`/isaac-sim`
  - Isaac Python：`/isaac-sim/python.sh`
  - 宿主机 `/home/zhangdawei` 已挂载进容器，宿主与容器路径一致

## 2. 工具执行规范

1. **沙箱外执行**：`ssh` / `scp` / `rsync` 需要网络访问，调用 `run_command` 时必须传 `BypassSandbox: true`，只对真正需要走网络的命令提权。
2. **容器隔离**：只允许操作 `p6000-isaacsim-zhangdawei`，严禁停止、重启或 exec 进入其他用户的 `p6000-isaacsim-*` 容器。
3. **非交互参数**：自动化排查优先加 `-o BatchMode=yes -o ConnectTimeout=5`，避免密码提示卡死。

## 3. 常用命令模板

### 检查连通性与 GPU/容器状态
```bash
ssh -o BatchMode=yes -o ConnectTimeout=5 xynova "hostname && nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader && docker ps --filter name=p6000-isaacsim-zhangdawei --format '{{.Names}} {{.Status}}'"
```

### 在容器内执行 Python / Isaac Sim 任务
```bash
ssh xynova "docker exec p6000-isaacsim-zhangdawei bash -lc '/isaac-sim/python.sh /home/zhangdawei/<path_to_script.py>'"
```

### 同步本机改动到 P6000
```bash
rsync -az --delete <local_dir>/ xynova:/home/zhangdawei/<remote_dir>/
```
