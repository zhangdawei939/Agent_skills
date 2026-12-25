---
name: simready-asset-delivery
description: >-
  Tiered verification and standardized SimReady delivery packaging for 3D
  robotics assets across MuJoCo and Isaac Sim / IsaacLab. Use when asked to
  verify, audit, package, or deliver a 3D simulation asset (MJCF, USD/USDZ),
  run lightweight MuJoCo pre-checks before Isaac Sim validation, check
  visual-vs-collision alignment, or produce a standard delivery bundle
  (asset + preview + reports + manifest). Do not run through `agy`.
---

# SimReady Asset Verification & Delivery

先用 **MuJoCo 做轻量化快检（Tier 1，秒级）** 过滤几何、质量、质心与碰撞对齐问题，再按**最终交付目标引擎**决定是否进入 **USD 静态校验与 Isaac Sim 无头实测（Tier 2）**，最终统一打包为 **目标资产 + preview + 测试报告** 的标准交付包。

> **执行原则**：直接读取本 skill 并用 `py` / `blender` / `isaac` 运行脚本；**禁止把 `agy` 当中间层**（无需通过 `agy` 进行，这是需要避免的 avoid）。

---

## 1. 核心架构：单一真相源 + 按目标分流

```text
[上游源资产：Blender + 物理规格 JSON]  ← 单一真相源 (SSOT)
        │
        ├──▶ 导出 MJCF ──▶ Tier 1: MuJoCo 轻量化验证（秒级，必做）
        │                    ├─ blender-creation / mujoco-audit 10 场景
        │                    ├─ 多刚体自由接触测试（若含堆叠/容器/多体）
        │                    └─ 必出图：visual_vs_collision 叠加对比
        │
        └──▶ 导出 USD/USDZ（仅当交付目标含 isaac / both 时）
                         ──▶ Tier 2a: pxr 静态校验（validate_usd_simready.py，1s）
                         ──▶ Tier 2b: Isaac 无头 PhysX + 渲染验收（isaac_verify_asset.py，~47s）
                                     │
                                     ▼
                  [标准交付包：pack_delivery_bundle.py]
              asset/ + preview/ + reports/ + manifest.json + README.md
```

**不要做有损格式转换**：不要把 MJCF 直接转成 USD 当最终资产，也不要反过来。Blender + 物理参数表作为 SSOT 同源导出 MJCF 与 USD。

### 目标环境分流表

| 最终交付目标 (`--target-engine`) | 必跑阶段 | 通过门槛 |
| :--- | :--- | :--- |
| `mujoco` | Tier 1（MuJoCo 审计 + 自由接触补充 + 叠加图） | `mujoco_audit` 无 FAIL，稳态穿透/漂移达标，含 `visual_vs_collision` 图 |
| `isaac` | Tier 1（快检几何/质量/对齐）→ Tier 2a（pxr 静态校验）→ Tier 2b（Isaac 无头实测） | Tier 2a `PASS/WARN`（无 ERROR），Tier 2b `PASS`，USDZ 自包含，Isaac 沉降无 NaN/飞出 |
| `both` | Tier 1 + Tier 2a + Tier 2b | 两端均达标，双格式入 `asset/` |

---

## 2. Tier 1（MuJoCo）能挡掉什么、挡不掉什么

Tier 1 用来低成本挡掉 80% 基础错误（尺寸单位、坐标系 `Z-up`、质量/惯量量级、视觉与碰撞网格偏移、基本刚体堆叠）。但以下 4 类问题 **MuJoCo 通过 ≠ Isaac Sim 通过**，交付 Isaac 时必须在 Tier 2 验证：

1. **凹面与薄壁空腔碰撞**：MuJoCo 软接触能容忍轻微穿模；PhysX 对薄壁容器/托盘极易穿透或弹飞，需验证凸分解（CoACD/VHACD）或拼装原语，以及 `contactOffset`/`restOffset`。
2. **未冻结的非均匀缩放**：USD 允许 `xformOp:scale`，但 `RigidBodyAPI` 或网格碰撞体带非均匀缩放常导致 PhysX 碰撞体错位或报错。
3. **关节与驱动语义差异**：门/抽屉/旋钮等铰接资产，MuJoCo 的 `tendon`/阻尼与 Isaac `ArticulationRootAPI`/`DriveAPI` 参数不互通。
4. **材质与法线坐标系**：RTX / `UsdPreviewSurface` / MDL 对粗糙度、金属度、透明塑料（`opacity`）与法线方向敏感，需用 Isaac RTX 预览确认外观。

---

## 3. 标准交付包结构（Delivery Bundle）

所有验收交付统一输出到 `<bundle_dir>`（例如 `results/<task_id>/bundle/<name>_v<ver>/`）：

```text
<asset_name>_v<version>/
├── manifest.json                 # 总索引：版本、目标引擎、结论(PASS/WARN/FAIL/INCOMPLETE)、文件清单
├── README.md                     # 一页纸资产卡片：尺寸/质量/坐标系/适用引擎/已知限制
├── asset/                        # 【目标资产】开箱即用，内部全相对路径
│   ├── mjcf/                     #   model.xml + meshes/ + textures/（若交付 MuJoCo）
│   └── usd/                      #   <name>.usdz（推荐单文件）或 <name>.usda + 依赖（若交付 Isaac）
├── preview/                      # 【可视化预览】人审不打开仿真器即可验收
│   ├── visual_vs_collision.png   #   ★ 强制：视觉网格 vs 碰撞体半透明叠加对比
│   ├── contact_sheet.png         #   多视角外观 / 尺寸 / 材质拼图
│   └── *.gif / *.mp4 / isaac_*.png  # 物理测试动图（沉降/跌落/推力）与 Isaac RTX 渲染图
└── reports/                      # 【测试报告】机审门禁与指标溯源
    ├── summary.json              #   汇总指标 + 阈值判定（PASS/WARN/FAIL）
    ├── mujoco_audit.json         #   Tier 1 MuJoCo 体检报告
    ├── usd_static_audit.json     #   Tier 2a pxr 静态校验报告（若含 Isaac）
    └── isaac_audit.json          #   Tier 2b Isaac Sim 无头实测报告（若含 Isaac）
```

> 字段规范与阈值标准见 [references/bundle_schema.md](references/bundle_schema.md)。

---

## 4. 直接调用脚本工作流

在远端沙箱（`xynova:~/zdw_remote_bot`）执行前先 `source env.sh`（通过 `bin/rb run` 会自动加载）：

### Step 1：Tier 1 MuJoCo 验证与叠加图
- 若新建资产，先按 `blender-creation` 与 `mujoco-audit` 完成模型与 10 场景体检。
- 若是多刚体/堆叠/容器资产，务必补跑 `freejoint` 自由接触测试（`mujoco-audit` 会把子体挂在 carrier 上，测不出多体内部接触穿透）。
- 导出 **视觉网格 vs 碰撞体叠加对比图**（`preview/visual_vs_collision.png`）。

### Step 2：Tier 2a USD 静态校验（1s，无需启动 Isaac）
```bash
py <SKILL_DIR>/scripts/validate_usd_simready.py \
  <asset.usdz_or_usda> \
  --out reports/usd_static_audit.json
```
检查项目：`upAxis=Z`、`metersPerUnit=1.0`、`defaultPrim`、`RigidBodyAPI`、`MassAPI`、每个刚体是否绑定碰撞体、视觉/碰撞分离（`purpose=guide`）、刚体/碰撞体是否存在未冻结非均匀缩放、USDZ 自包含依赖列表、世界空间包围盒。

### Step 3：Tier 2b Isaac Sim 无头实测 + RTX 预览（~47s，需容器）
```bash
isaac <SKILL_DIR>/scripts/isaac_verify_asset.py \
  --usd <asset.usdz_or_usda> \
  --settle-steps 120 \
  --render-dir preview \
  --out reports/isaac_audit.json
```
- 脚本会在临时舞台放置静态支撑平面并开启重力步进，验证刚体/碰撞体数量、全程 `finite`（无 NaN/Inf）、稳态漂移与防穿地，并可选用 Replicator 渲染 `isaac_f3q.png` 与 `isaac_top.png`。
- 脚本末尾显式 `os.fsync` 后调用 `os._exit(0)`，避免 `SimulationApp.close()` 挂起。

### Step 4：打包标准交付包
```bash
py <SKILL_DIR>/scripts/pack_delivery_bundle.py \
  --name sugar_box_stack \
  --version 1.0.0 \
  --target-engine both \
  --usd path/to/sugar_box_stack.usdz \
  --mjcf path/to/mjcf_dir_or_xml \
  --preview path/to/preview/* \
  --mujoco-report path/to/mujoco_audit.json \
  --usd-report reports/usd_static_audit.json \
  --isaac-report reports/isaac_audit.json \
  --out-dir bundle/sugar_box_stack_v1.0.0
```
打包脚本会自动校验目标引擎所需的报告是否齐全，生成 `reports/summary.json`、`manifest.json` 和一页纸 `README.md`。

---

## 5. 注意事项

- **不要主动把大体积资产拉回本机**：默认保留在远端沙箱 `results/<task>/` 或交付目录；审阅时优先拉回 `reports/summary.json` 与 `preview/`。
- **Isaac 容器共享边界**：远端只通过 `isaac`（`--user`）运行，严禁访问容器内 `/run/host`，严禁 kill 其他 UID 进程；用 `rb run --timeout 300` 给足冷启动时间（~47s 启动 + 物理 + 渲染）。
