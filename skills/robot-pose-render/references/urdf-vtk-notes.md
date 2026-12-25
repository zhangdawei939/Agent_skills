# VTK / URDF offscreen notes

Bundled in `scripts/render_urdf_pose.py`. Pure URDF + VTK (no Isaac, ~0.5 s per view) — use this to sweep dozens of sign/mount/offset hypotheses before launching Isaac Sim. Automatically uses OpenGL `vtkRenderWindow` when an X11 `DISPLAY` is reachable, and falls back to a headless painter-algorithm rasterizer on decimated `vtkPolyData` when running without X11 (avoiding `vtkXOpenGLRenderWindow` `SIGABRT` crashes).

## Interface (`scripts/render_urdf_pose.py`)

| Name | Meaning |
|---|---|
| `URDF(urdf_path, pkg_root=None)` | Parses URDF links/joints; `.fk(q)` → `{link_name: 4x4}` in world (`q` in radians) |
| `U`, `PKG`, `URDF_PATH` | Optional module defaults, initially `None`; pass the URDF explicitly |
| `q_of({side: [7 deg]})` | Converts `{side: [J1..J7 deg]}` to `{<side>_arm_Joint1..7: rad}` |
| `add_link(ren, link, T, color, opacity=1.0, urdf=U)` | Adds one link visual STL mesh transformed by `T` |
| `add_marker(ren, pos, color, r=0.022)` | Adds a small sphere at `pos` (e.g. flange or palm point) |
| `add_axes(ren, T, scale=0.08)` | Adds an RGB frame triad at `T` for inspecting a suspect joint frame |
| `build(ren, q, urdf=U)` | Renders full robot with distinct left (blue) / right (coral) arm colors and palm markers |
| `clearance(urdf, T_world, link_a, link_b)` | Signed minimum distance (m) from `link_a` vertices to `link_b` mesh via `vtkImplicitPolyDataDistance` |
| `render(builder, out_png, camera, focal, fov, width, height, up)` | Offscreen render (OpenGL VTK or headless fallback) |

Known-good camera presets (`VIEWS` in `render_urdf_pose.py`) for a ~1.8 m humanoid:

```python
VIEWS = {
    'front':      ((2.75, 0.00, 1.45), (0.02, 0.00, 1.06), 24.0),
    'f3q':        ((2.35, 2.05, 1.62), (0.04, 0.00, 1.04), 26.0),
    'f3q_left':   ((2.35, -2.05, 1.62), (0.04, 0.00, 1.04), 26.0),
    'top':        ((0.28, 0.00, 3.50), (0.10, 0.00, 1.00), 26.0),
    'left_side':  ((0.05, 2.95, 1.35), (0.05, 0.00, 1.05), 26.0),
    'right_side': ((0.05, -2.95, 1.35), (0.05, 0.00, 1.05), 26.0),
}
```

(FOV 24–26° is vertical FOV in degrees, matching VTK's `SetViewAngle`.)

## Scope and limitations

The parser reads STL visual meshes, one package root, fixed/revolute/continuous/prismatic joints and basic origins/axes. It does not implement primitive geometry, mimic joints, arbitrary ROS package resolution, materials, or full URDF semantics. Missing STL files and unsupported mesh extensions raise errors; primitives are omitted. The CLI maps all values as angles and is intended for rotational joints. FK does not enforce limits. Unspecified joints are zero. Synthesized hand-palm frames use a hard-coded 8 cm offset and are only a visual aid. Headless rendering sorts triangles by mean depth (not a Z-buffer), so intersecting or overlapping surfaces can be drawn incorrectly. Camera presets and link colors are robot-specific.

## Sign conventions and pose data (Pebble EVT2 worked example)

- URDF joints are revolute about local `z`; URDF `rpy` composes `Rz·Ry·Rx`.
- **Convention split across Pebble assets**:
  - **Raw URDF, GentoSDK / ROC, and `v3.1.usd` (`legacy`)**: Left/right mirror pose obeys `q_L = [-1, +1, -1, +1, -1, +1, -1] · q_R`.
  - **`pebble_prima1_evt2_v4.0.usd` (`pebble_v4`)**: Right-arm USD joint frames for J1/J3/J5/J7 are flipped relative to URDF/v3.1 so that a symmetric mirror pose uses **identical signs on both arms (`q_L = q_R`)**. Converting from URDF/SDK angles to v4.0 USD requires multiplying the right arm by `[-1, +1, -1, +1, -1, +1, -1]`.
- For a single rotational joint, flipping the axis is equivalent to negating its angle; changing the joint origin or frame is a different hypothesis.

Recorded poses used in diagnosis (degrees, **URDF / SDK / v3.1 convention**):

| Pose | Left J1..J7 | Right J1..J7 |
|---|---|---|
| `ready` (ROS record) | -0.012, -60.009, -90.049, -90.000, +60.029, 0.000, +0.009 | +0.007, -60.008, +89.999, -89.991, -59.977, +0.005, +0.002 |
| `grasp_fixed` (after UI→URDF fix) | -32.090, -90.000, -90.050, -70.080, -18.900, +13.210, -48.760 | -8.370, -90.000, +90.040, -98.090, -22.490, +11.520, +35.430 |
| Baked in `v3.1_pos_init.usd` | -42.972, -89.954, -91.673, -51.566, +91.673, 0, 0 | +42.972, -89.954, +91.673, -51.566, -91.673, 0, 0 |
| Baked in `v4.0_pos_init.usd` (v4 convention!) | +0.5, -78.5, -88.2, -104.1, +89.5, 0, 0 | +0.5, -78.5, -88.2, -104.1, +89.5, 0, 0 |

The grasp pose required `UI_TO_URDF_LEFT = [-1,+1,-1,+1,+1,+1,+1]` applied to the controller UI values (J1 and J3 negated), whereas the `ready` ROS record worked unchanged. Those two facts cannot both be produced by one static model change — which is the classic "two data sources mixed in one comparison" diagnosis.

## Clearance checks

`clearance(urdf, T_world, link_a, link_b)` uses `vtkImplicitPolyDataDistance` in world coordinates to compute signed distance (meters) from `link_a`'s vertices to `link_b`'s mesh — a directional vertex-to-surface approximation using only the first visual mesh per link, potentially decimated. Sign depends on mesh orientation and watertightness; it can miss intersections and is not a collision or safety certification.

## Hypothesis sweep pattern

Score each candidate (base flip, axis sign, single-joint frame offset) against **all** recorded poses simultaneously:

```python
for cand in candidates:
    rt_ready = u.fk(q_of(cand['ready']))
    rt_grasp = u.fk(q_of(cand['grasp']))
    err_ready = np.linalg.norm(rt_ready['left_hand_palm'][:3, 3] - truth_ready)
    dz = rt_grasp['left_hand_palm'][2, 3] - rt_grasp['right_hand_palm'][2, 3]
    dx = rt_grasp['left_hand_palm'][0, 3] - rt_grasp['right_hand_palm'][0, 3]
    ok = err_ready < 0.04 and dz > 0.03 and dx > 0.03
```

A candidate that passes only one pose is rejected.
