# Isaac Sim headless rendering notes (written for 6.1; other versions require verification)

## Launch

```bash
<isaac_root>/python.sh script.py            # python.sh = bundled interpreter
```

`SimulationApp` consumes `sys.argv` after `--`; parse your own args before creating it (the bundled script does this).

```python
from isaacsim import SimulationApp
app = SimulationApp({'headless': True, 'renderer': 'RayTracedLighting',
                     'width': 1280, 'height': 720, 'anti_aliasing': 4,
                     'create_new_stage': True})
```

Startup ~40 s including extensions. Batch every pose/view into one process; a second launch costs more than a second view.

## Joints

- `Articulation(prim_paths_expr=root, name=...)` then `.initialize()`.
- **`art.joint_names` includes fixed joints** (85 for this robot); `art.get_joint_positions()` is indexed by **`art.dof_names`** (63). Indexing positions with `joint_names` silently writes the wrong joints. Always build `idx = {n: i for i, n in enumerate(art.dof_names)}`.
- Isaac APIs take **radians**; the USD stores `drive:angular:physics:targetPosition` and `state:angular:physics:position` in **degrees**, and limits in degrees. Reading the USD directly gives degrees — useful for learning what pose an asset ships with.
- Set both `set_joint_positions(q)` and `set_joint_position_targets(q)`; otherwise the angular drives pull the links back toward the baked target on every step.
- `world.get_physics_context().set_gravity(0.0)` so a commanded pose does not sag while settling; step ~90 frames at `physics_dt=1/120`.
- Verify with `art.get_joint_positions()` after stepping — report the resolved degrees, not the requested ones.
- `get_dof_positions()` does not exist in 6.1; use `get_joint_positions()`.

## Cameras

```python
view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), Gf.Vec3d(0, 0, 1))
xf = UsdGeom.Xformable(UsdGeom.Camera.Define(stage, '/World/Cam'))
xf.ClearXformOpOrder(); xf.AddTransformOp().Set(view.GetInverse())
cam.CreateFocalLengthAttr(30.0)
cam.CreateHorizontalApertureAttr(20.955)                 # 35 mm film gate
cam.CreateVerticalApertureAttr(20.955 * h / w)           # MUST match aspect
cam.CreateClippingRangeAttr(Gf.Vec2f(0.02, 40.0))
```

- Forgetting the aperture aspect crops the shot: at 50 mm with a 2.75 m distance only ~0.65 m of height is visible.
- 30 mm focal at 4.3 m gives a full-body portrait of a ~1.8 m robot on 1280×720.
- Straight-down views are degenerate with `up=+Z`: detect `abs(fwd.z) > 0.95` and switch `up` to `(0,1,0)`; then image-right = +X and image-up = +Y.
- Install the camera prim under the stage root, not under the robot, so pose changes do not move it.

## Lights and backdrop

No lights ship with these assets. A workable rig for white plastic:

| prim | type | value |
|---|---|---|
| `/World/DomeLight` | DomeLight | intensity 450 |
| `/World/KeyLight` | DistantLight | 1400, angle 8, rotateXYZ (48, 0, 28) |
| `/World/FillLight` | DistantLight | 400, rotateXYZ (70, 0, 200) |
| `/World/Ground` | Mesh + UsdPreviewSurface | diffuse (0.16,0.17,0.19), roughness 0.85 |

A dark floor gives the white shell an edge. Without it, frames average ~225/255 and detail disappears.

## Capture

```python
rp = rep.create.render_product(cam_path, (w, h))
annot = rep.AnnotatorRegistry.get_annotator('rgb'); annot.attach([rp])
for _ in range(5):
    rep.orchestrator.step(rt_subframes=16, delta_time=0.0, pause_timeline=True)
rgb = np.asarray(annot.get_data())[..., :3]
```

- `rt_subframes=16` + a few steps removes first-frame noise/black frames.
- Save with PIL/Pillow; `annot.get_data()` may return RGBA.
- The bundled script reuses one camera and render product across views, then detaches and destroys them at the end.

## Harmless log noise

- `attribute material:binding not found for path .../left_arm_Link5` — asset authoring gap, not your bug.
- `OgnSdPostRenderVarToHost : rendervar copy from texture directly to host buffer is counter-performant` — expected for one-shot offscreen grabs.

## Other things that bit us

- The pose baked in a `*_pos_init.usd` is not necessarily the deployment's "ready" pose; read `drive:angular:physics:targetPosition` and compare against the recorded angles before trusting either.
- Asset conventions differ between versions: for one Pebble pair, v3.1 writes both arms from the raw SDK values while v4.0 multiplies the right arm by `[-1,+1,-1,+1,-1,+1,-1]`. Check the loader (`_q_to_sdk` style helpers) instead of assuming.
