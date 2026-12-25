# SimReady Delivery Bundle Schema & Thresholds

## 1. `reports/summary.json` 核心字段与判定阈值

```json
{
  "asset_name": "sugar_box_stack",
  "version": "1.0.0",
  "target_engine": "both",
  "overall_status": "PASS",
  "gates": {
    "tier1_mujoco": { "status": "PASS", "required": true },
    "tier2a_usd_static": { "status": "PASS", "required": true },
    "tier2b_isaac_sim": { "status": "PASS", "required": true },
    "preview_bundle": { "status": "PASS", "has_visual_vs_collision": true }
  },
  "warnings": [],
  "errors": []
}
```

### 推荐硬阈值（默认门禁）

| 阶段 | 指标 | PASS | WARN / CHECK | FAIL |
| :--- | :--- | :--- | :--- | :--- |
| Tier 1 (MuJoCo) | 数值稳定性 | 全程 `finite=true`，无飞出 | — | 出现 NaN / Inf / 爆飞 |
| Tier 1 (MuJoCo) | 静置漂移（2s） | 平移 `< 1 mm`，倾角 `< 1°` | `1–5 mm` 或 `1–3°` | `> 5 mm` 或翻倒 |
| Tier 1 (MuJoCo) | 稳态接触穿透 | `< 1 mm` | `1–5 mm`（需在报告注明部位） | `> 5 mm` 或穿板/漏出 |
| Tier 2a (USD Static) | 坐标系与单位 | `upAxis="Z"`, `metersPerUnit=1.0`, 有 `defaultPrim` | — | 任意一项不满足或阶段打不开 |
| Tier 2a (USD Static) | 刚体与碰撞 | 每个 `RigidBodyAPI` 有 `>= 1` 碰撞体与正质量 | 存在未冻结非均匀 `scale` | 存在无碰撞体的刚体 |
| Tier 2a (USD Static) | 自包含性（USDZ） | `composition_asset_dependencies == []` | `.usda` 存在外部相对依赖 | 存在绝对路径或失效引用 |
| Tier 2b (Isaac Sim) | 加载与物理沉降 | 阶段打开、刚体/碰撞体数匹配、沉降后 `finite=true`、末段平移漂移 `< 2 mm` | `2–5 mm` 末段漂移 | 穿地（掉落超过 `0.1 m`）、NaN、加载失败 |
| Preview | 视觉与碰撞对齐图 | 存在 `visual_vs_collision*` | 缺少叠加对比图（需人工补审） | 无任何预览图 |

### `overall_status` 判定规则

1. 任意 `required == true` 门禁为 `FAIL` → `FAIL`。
2. 任意 `required == true` 门禁缺失 → `INCOMPLETE`（不可标为 `PASS`）。
3. 所有必需门禁均无 `FAIL` 与缺失，但存在 `WARN` / `CHECK` → `WARN`。
4. 所有必需门禁均为 `PASS` 且预览图完整 → `PASS`。

---

## 2. `manifest.json` 结构

```json
{
  "schema_version": "1.0",
  "asset_name": "sugar_box_stack",
  "version": "1.0.0",
  "created_at": "2026-11-30T10:00:00Z",
  "target_engine": "both",
  "overall_status": "PASS",
  "source_of_truth": "blender + asset_spec",
  "assets": {
    "mjcf": ["asset/mjcf/..."],
    "usd": ["asset/usd/sugar_box_stack.usdz"]
  },
  "previews": ["preview/visual_vs_collision.png", "preview/contact_sheet.png"],
  "reports": [
    "reports/summary.json",
    "reports/mujoco_audit.json",
    "reports/usd_static_audit.json",
    "reports/isaac_audit.json"
  ]
}
```
