#!/usr/bin/env python3
"""Tier 2b: Headless Isaac Sim verification + PhysX settle + optional RTX render.

Run through the sandbox Isaac wrapper (not cadenv Python):
  isaac isaac_verify_asset.py --usd <asset.usdz> --settle-steps 120 \
      --render-dir preview --out reports/isaac_audit.json

Always flushes output with os.fsync and calls os._exit(...) to avoid
SimulationApp.close() hangs.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Headless Isaac Sim PhysX & RTX verification.")
    ap.add_argument("--usd", required=True, help="Path to .usd/.usda/.usdc/.usdz asset")
    ap.add_argument("--out", default="reports/isaac_audit.json", help="Output JSON report path")
    ap.add_argument("--settle-steps", type=int, default=120, help="Physics steps to run (0 = import check only)")
    ap.add_argument("--physics-dt", type=float, default=1.0 / 60.0, help="Physics timestep in seconds")
    ap.add_argument("--drop-clearance", type=float, default=0.005, help="Initial height above support plane (m)")
    ap.add_argument("--render-dir", default=None, help="Optional directory to save RTX f3q/top PNG previews")
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--expect-bodies", type=int, default=None)
    ap.add_argument("--expect-colliders", type=int, default=None)
    return ap.parse_args()


def _quat_angle_deg(q1: Tuple[float, float, float, float], q2: Tuple[float, float, float, float]) -> float:
    dot = abs(sum(a * b for a, b in zip(q1, q2)))
    dot = min(1.0, max(-1.0, dot))
    return math.degrees(2.0 * math.acos(dot))


def main() -> None:
    args = parse_args()
    usd_path = Path(args.usd).resolve()
    out_path = Path(args.out).resolve()

    from isaacsim import SimulationApp

    app = SimulationApp(
        {
            "headless": True,
            "renderer": "RayTracedLighting",
            "width": args.width,
            "height": args.height,
            "anti_aliasing": 4,
            "create_new_stage": True,
        }
    )

    import numpy as np
    import omni.usd
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade
    from isaacsim.core.api import World

    errors: List[str] = []
    warnings: List[str] = []

    ctx = omni.usd.get_context()
    opened = bool(ctx.open_stage(str(usd_path)))
    stage = ctx.get_stage() if opened else None
    if not opened or stage is None:
        result = {
            "asset_path": str(usd_path),
            "status": "FAIL",
            "pass": False,
            "isaac_stage_opened": False,
            "errors": [f"Failed to open USD stage in Isaac Sim: {usd_path}"],
            "warnings": [],
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        print(json.dumps(result, indent=2), flush=True)
        os._exit(1)

    root = stage.GetDefaultPrim()
    has_default_prim = bool(root and root.IsValid())
    if not has_default_prim:
        errors.append("Missing defaultPrim in Isaac stage.")
        iter_prims = stage.Traverse()
    else:
        iter_prims = Usd.PrimRange(root)

    bodies: List[Usd.Prim] = []
    colliders: List[str] = []
    articulations: List[str] = []
    for prim in iter_prims:
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            bodies.append(prim)
        if prim.HasAPI(UsdPhysics.CollisionAPI):
            colliders.append(str(prim.GetPath()))
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            articulations.append(str(prim.GetPath()))

    if args.expect_bodies is not None and len(bodies) != args.expect_bodies:
        errors.append(f"Expected {args.expect_bodies} rigid bodies, found {len(bodies)}.")
    if args.expect_colliders is not None and len(colliders) != args.expect_colliders:
        errors.append(f"Expected {args.expect_colliders} colliders, found {len(colliders)}.")

    bbox_target = root if has_default_prim else stage.GetPseudoRoot()
    bbox_cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(),
        [UsdGeom.Tokens.default_, UsdGeom.Tokens.guide],
    )
    bbox = bbox_cache.ComputeWorldBound(bbox_target).ComputeAlignedRange()
    bmin = [float(v) for v in bbox.GetMin()]
    bmax = [float(v) for v in bbox.GetMax()]
    bsize = [float(v) for v in bbox.GetSize()]
    bcenter = [0.5 * (bmin[i] + bmax[i]) for i in range(3)]
    ground_z = bmin[2] - float(args.drop_clearance)

    # Add transient studio lights + support plane for verification (never modifies source USD file)
    if not stage.GetPrimAtPath("/World/__VerifyDomeLight").IsValid():
        UsdLux.DomeLight.Define(stage, "/World/__VerifyDomeLight").CreateIntensityAttr(500.0)
    if not stage.GetPrimAtPath("/World/__VerifyKeyLight").IsValid():
        key = UsdLux.DistantLight.Define(stage, "/World/__VerifyKeyLight")
        key.CreateIntensityAttr(1500.0)
        key.CreateAngleAttr(8.0)
        UsdGeom.Xformable(key).AddRotateXYZOp().Set(Gf.Vec3f(45.0, 0.0, 35.0))

    ground_path = "/World/__VerifyGround"
    if not stage.GetPrimAtPath(ground_path).IsValid():
        ground = UsdGeom.Cube.Define(stage, ground_path)
        ground.CreateSizeAttr(1.0)
        xf = UsdGeom.Xformable(ground.GetPrim())
        xf.AddTranslateOp().Set(Gf.Vec3d(bcenter[0], bcenter[1], ground_z - 0.05))
        xf.AddScaleOp().Set(Gf.Vec3f(20.0, 20.0, 0.1))
        UsdPhysics.CollisionAPI.Apply(ground.GetPrim())
        mat = UsdShade.Material.Define(stage, "/World/__VerifyGroundMat")
        sh = UsdShade.Shader.Define(stage, "/World/__VerifyGroundMat/Surface")
        sh.CreateIdAttr("UsdPreviewSurface")
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.22, 0.23, 0.26))
        sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.85)
        mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
        UsdShade.MaterialBindingAPI.Apply(ground.GetPrim()).Bind(mat)

    def snapshot_poses() -> Dict[str, Tuple[List[float], Tuple[float, float, float, float]]]:
        xc = UsdGeom.XformCache(Usd.TimeCode.Default())
        out: Dict[str, Tuple[List[float], Tuple[float, float, float, float]]] = {}
        for bp in bodies:
            m = xc.GetLocalToWorldTransform(bp)
            t = m.ExtractTranslation()
            q = m.ExtractRotationQuat()
            im = q.GetImaginary()
            out[str(bp.GetPath())] = (
                [float(t[0]), float(t[1]), float(t[2])],
                (float(q.GetReal()), float(im[0]), float(im[1]), float(im[2])),
            )
        return out

    physics_metrics: Dict[str, Any] = {
        "settle_steps": int(args.settle_steps),
        "physics_dt": float(args.physics_dt),
        "ground_z_m": round(ground_z, 6),
        "finite": True,
        "max_drop_m": 0.0,
        "late_translation_drift_m": 0.0,
        "late_rotation_drift_deg": 0.0,
    }

    world = World(physics_dt=float(args.physics_dt), rendering_dt=float(args.physics_dt))
    world.reset()

    rigid_view = None
    body_paths = [str(bp.GetPath()) for bp in bodies]
    if body_paths:
        try:
            from isaacsim.core.prims import RigidPrim

            rigid_view = RigidPrim(prim_paths_expr=body_paths, name="verify_rigid_bodies")
            rigid_view.initialize()
        except Exception:
            rigid_view = None

    def snapshot_poses_live() -> Dict[str, Tuple[List[float], Tuple[float, float, float, float]]]:
        if rigid_view is not None:
            try:
                pos, quat = rigid_view.get_world_poses()
                pos_np = np.asarray(pos, dtype=float)
                quat_np = np.asarray(quat, dtype=float)
                out: Dict[str, Tuple[List[float], Tuple[float, float, float, float]]] = {}
                for idx, bpath in enumerate(body_paths):
                    p = pos_np[idx]
                    q = quat_np[idx]
                    out[bpath] = (
                        [float(p[0]), float(p[1]), float(p[2])],
                        (float(q[0]), float(q[1]), float(q[2]), float(q[3])),
                    )
                return out
            except Exception:
                pass
        return snapshot_poses()

    poses_init = snapshot_poses_live()
    poses_mid = poses_init
    mid_step = max(1, args.settle_steps // 2)

    if args.settle_steps > 0:
        for step_idx in range(1, args.settle_steps + 1):
            world.step(render=False)
            if step_idx == mid_step:
                poses_mid = snapshot_poses_live()
        poses_end = snapshot_poses_live()

        all_finite = True
        max_drop = 0.0
        max_late_trans = 0.0
        max_late_rot = 0.0

        for path, (p0, _) in poses_init.items():
            pm, qm = poses_mid[path]
            pe, qe = poses_end[path]
            vals = p0 + pm + pe + list(qm) + list(qe)
            if not all(math.isfinite(v) for v in vals):
                all_finite = False
                continue
            drop = p0[2] - pe[2]
            if drop > max_drop:
                max_drop = drop
            drift = float(np.linalg.norm(np.array(pe) - np.array(pm)))
            if drift > max_late_trans:
                max_late_trans = drift
            rd = _quat_angle_deg(qm, qe)
            if rd > max_late_rot:
                max_late_rot = rd

        physics_metrics["finite"] = all_finite
        physics_metrics["max_drop_m"] = round(max_drop, 6)
        physics_metrics["late_translation_drift_m"] = round(max_late_trans, 6)
        physics_metrics["late_rotation_drift_deg"] = round(max_late_rot, 4)

        if not all_finite:
            errors.append("Non-finite (NaN/Inf) rigid body transforms detected during Isaac PhysX settle.")
        if max_drop > max(0.10, args.drop_clearance + 0.05):
            errors.append(
                f"Asset dropped {max_drop:.4f} m (> threshold); possible tunneling through ground or missing collider."
            )
        if max_late_trans > 0.005:
            errors.append(f"Excessive post-settle translation drift: {max_late_trans:.5f} m.")
        elif max_late_trans > 0.002:
            warnings.append(f"Moderate post-settle translation drift: {max_late_trans:.5f} m.")
        if max_late_rot > 5.0:
            warnings.append(f"Post-settle rotation drift: {max_late_rot:.2f} deg.")

    rendered_files: List[str] = []
    if args.render_dir:
        import omni.replicator.core as rep
        from PIL import Image

        render_dir = Path(args.render_dir).resolve()
        render_dir.mkdir(parents=True, exist_ok=True)

        # Recompute bbox after settle
        bbox_after = bbox_cache.ComputeWorldBound(bbox_target).ComputeAlignedRange()
        amin = [float(v) for v in bbox_after.GetMin()]
        amax = [float(v) for v in bbox_after.GetMax()]
        asize = [float(v) for v in bbox_after.GetSize()]
        target = [0.5 * (amin[i] + amax[i]) for i in range(3)]
        radius = max(0.05, 0.5 * math.sqrt(sum(s * s for s in asize)))
        dist = max(0.35, radius * 2.8)

        cam_path = "/World/__VerifyCam"
        cam = UsdGeom.Camera.Define(stage, cam_path)
        cam.CreateFocalLengthAttr(30.0)
        cam.CreateHorizontalApertureAttr(20.955)
        cam.CreateVerticalApertureAttr(20.955 * args.height / args.width)
        cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))

        rp = rep.create.render_product(cam_path, (args.width, args.height))
        annot = rep.AnnotatorRegistry.get_annotator("rgb")
        annot.attach([rp])

        def set_lookat(eye: List[float], tgt: List[float]) -> None:
            fwd = Gf.Vec3d(*[tgt[i] - eye[i] for i in range(3)])
            up = Gf.Vec3d(0, 1, 0) if abs(float(fwd.GetNormalized()[2])) > 0.95 else Gf.Vec3d(0, 0, 1)
            view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*tgt), up)
            xf = UsdGeom.Xformable(cam.GetPrim())
            xf.ClearXformOpOrder()
            xf.AddTransformOp().Set(view.GetInverse())

        views = {
            "isaac_f3q.png": [target[0] + dist * 0.72, target[1] - dist * 0.65, target[2] + dist * 0.48],
            "isaac_top.png": [target[0], target[1], target[2] + dist * 1.15],
        }
        for fname, eye in views.items():
            set_lookat(eye, target)
            for _ in range(4):
                app.update()
            rgb = annot.get_data()
            if rgb is not None and rgb.size > 0:
                img = Image.fromarray(np.asarray(rgb)[:, :, :3])
                out_png = render_dir / fname
                img.save(out_png)
                rendered_files.append(str(out_png))

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    result = {
        "asset_path": str(usd_path),
        "status": status,
        "pass": len(errors) == 0,
        "isaac_stage_opened": True,
        "default_prim": str(root.GetPath()) if has_default_prim else None,
        "rigid_body_count": len(bodies),
        "collider_count": len(colliders),
        "articulation_count": len(articulations),
        "bbox_size_m": [round(v, 6) for v in bsize],
        "physics": physics_metrics,
        "rendered_files": rendered_files,
        "warnings": warnings,
        "errors": errors,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    print(json.dumps(result, indent=2, ensure_ascii=False), flush=True)
    os._exit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()
