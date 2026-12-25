---
name: robot-pose-render
description: Use when previewing Isaac Sim USD assets or scenes offscreen, comparing robot joint poses from URDF or USD, investigating pose conventions, or assembling labelled preview images.
---

# USD asset and robot pose preview

For a generic USD asset or scene, use `scripts/preview_usd.py`; it does not require an articulation or joint values. It fits cameras to the target's world-space bounds and stage up axis without changing the asset's authored scale. By default it frames the whole stage. Use `--prim /path` to frame a specific prim; other scene contents remain visible. Bounds depend on loaded payloads, purposes and authored extents; unresolved references or oversized ground planes may require choosing a target prim. The camera labels describe stage axes, not the semantic front of an arbitrary asset. Inspect and adjust the result. For animated scenes, current support is a default-time still, not animation playback.

```bash
/path/to/isaac-sim/python.sh scripts/preview_usd.py \
  --usd /path/to/asset.usd --prim /Asset --out /tmp/usd_preview \
  --views three-quarter front side top
```

Omit `--prim` to frame the whole stage. Use `--margin`, `--fov`, `--width` and `--height` to adjust framing, and `--no-light` to retain only the stage's own lighting. This uses Isaac Sim's renderer and requires a working supported GPU/driver. The added camera and light are authored to an in-memory session layer and are not saved to the source asset.

For robot poses, choose the renderer for the requested asset and evidence: the bundled URDF/VTK renderer is useful for quick geometric previews and sweeps; the Isaac renderer shows the specified USD articulation and materials. Use either independently; confirm in Isaac when USD behavior matters and the environment is available. A render alone does not establish agreement with physical hardware.

## Inputs and conventions

Identify the actual asset, articulation path where applicable, joint names and order, pose values, units, source, and whether values are measured or commanded. Check conventions against the specific robot and asset version; do not assume left/right mirror signs. The robot pose CLI angle arrays are **degrees** and default to names `{side}_arm_Joint{i}`. Supply `--joint-pattern` if needed. The URDF library FK takes radians (prismatic values are distances); the CLI is intended for angular joints. Missing or unspecified joints default to zero in URDF and to the initialized state in Isaac.

## Render

Paths below are relative to this skill's directory. Inspect `--help` for full options. Use a suitable Python environment rather than installing dependencies without checking the environment.

```bash
python3 scripts/render_urdf_pose.py --urdf /path/to/robot.urdf \
  --angles '{"left":[0,0,0,0,0,0,0],"right":[0,0,0,0,0,0,0]}' \
  --out /tmp/urdf_out --views front f3q top

/path/to/isaac-sim/python.sh scripts/render_isaac_pose.py \
  --usd /path/to/robot.usd --art /robot/articulation/root \
  --angles '{"left":[0,0,0,0,0,0,0],"right":[0,0,0,0,0,0,0]}' \
  --zero-joints --out /tmp/isaac_out --views front f3q top
```

Both accept `--poses` for batch JSON; use valid JSON or a JSON file. Isaac `--keep-init` renders the initialized articulation state and `--include-init` adds it to a batch. Isaac normally zeros `waist_joint` and `head_yaw_joint` for commanded poses; the example passes an empty `--zero-joints` to preserve them. Compare `RESOLVED_DEG` with the requested pose after stepping. Camera presets are sized for a particular humanoid; adjust framing to the actual model. For detailed limitations, API notes, and robot-specific examples, read [URDF notes](references/urdf-vtk-notes.md) or [Isaac notes](references/isaac-api-notes.md) as appropriate.

For comparisons, `python3 scripts/sheet.py spec.json sheet.png` combines images and labels; see its module docstring for the JSON schema. Identify the renderer, pose values, units, convention and views; state conclusions only when evidence supports them. Missing images appear as placeholders.

## Verify

Open the resulting images and inspect orientation, framing, missing geometry, and plausible joint poses. Check warnings and resolved joints, and report discrepancies or missing dependencies. The URDF fallback uses approximate painter ordering, and its synthesized palm points and mesh-based clearance estimates are not authoritative collision or hardware measurements. For physical comparisons, test multiple recorded poses and distinguish hypotheses from verified conclusions.
