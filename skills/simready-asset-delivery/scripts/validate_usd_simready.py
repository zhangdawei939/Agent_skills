#!/usr/bin/env python3
"""Tier 2a: Fast static SimReady validation for USD/USDA/USDC/USDZ without starting Isaac Sim.

Checks:
  - stage opens & valid defaultPrim
  - upAxis == "Z" and metersPerUnit == 1.0
  - RigidBodyAPI / CollisionAPI / MassAPI completeness
  - non-uniform scale risks on RigidBodyAPI or Mesh colliders
  - visual vs collision separation (purpose=guide)
  - asset dependency / USDZ self-containment
  - world-space bounding box

Outputs JSON report with status PASS / WARN / FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from pxr import Usd, UsdGeom, UsdPhysics


def _check_non_uniform_scale(prim: Usd.Prim) -> List[float] | None:
    xf = UsdGeom.Xformable(prim)
    if not xf:
        return None
    for op in xf.GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeScale:
            val = op.Get()
            if val is not None and len(val) == 3:
                vals = [abs(float(v)) for v in val]
                mn, mx = min(vals), max(vals)
                if mn > 0 and (mx / mn) > 1.01:
                    return [float(v) for v in val]
    return None


def inspect_usd(
    usd_path: Path,
    expect_bodies: int | None = None,
    expect_colliders: int | None = None,
) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []

    if not usd_path.exists():
        return {
            "asset_path": str(usd_path),
            "status": "FAIL",
            "pass": False,
            "errors": [f"File does not exist: {usd_path}"],
            "warnings": [],
        }

    stage = Usd.Stage.Open(str(usd_path))
    if stage is None:
        return {
            "asset_path": str(usd_path),
            "status": "FAIL",
            "pass": False,
            "errors": [f"Usd.Stage.Open failed: {usd_path}"],
            "warnings": [],
        }

    root = stage.GetDefaultPrim()
    has_default_prim = bool(root and root.IsValid())
    if not has_default_prim:
        errors.append("Missing valid defaultPrim on USD stage.")
        traverse_iter = stage.Traverse()
    else:
        traverse_iter = Usd.PrimRange(root)

    up_axis = UsdGeom.GetStageUpAxis(stage)
    meters_per_unit = float(UsdGeom.GetStageMetersPerUnit(stage))
    if up_axis != "Z":
        errors.append(f"Expected upAxis='Z', got '{up_axis}'.")
    if abs(meters_per_unit - 1.0) > 1e-6:
        errors.append(f"Expected metersPerUnit=1.0, got {meters_per_unit}.")

    bodies: List[Usd.Prim] = []
    colliders: List[Usd.Prim] = []
    articulations: List[str] = []
    joints: List[str] = []
    visual_prims: List[str] = []
    non_uniform_scale_risks: List[Dict[str, Any]] = []
    guide_colliders = 0

    for prim in traverse_iter:
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            bodies.append(prim)
            sc = _check_non_uniform_scale(prim)
            if sc is not None:
                non_uniform_scale_risks.append({"prim": str(prim.GetPath()), "kind": "RigidBody", "scale": sc})
        if prim.HasAPI(UsdPhysics.CollisionAPI):
            colliders.append(prim)
            purpose = UsdGeom.Imageable(prim).GetPurposeAttr().Get()
            if purpose == UsdGeom.Tokens.guide:
                guide_colliders += 1
            if prim.IsA(UsdGeom.Mesh):
                sc = _check_non_uniform_scale(prim)
                if sc is not None:
                    non_uniform_scale_risks.append({"prim": str(prim.GetPath()), "kind": "MeshCollider", "scale": sc})
        elif prim.IsA(UsdGeom.Gprim):
            visual_prims.append(str(prim.GetPath()))

        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            articulations.append(str(prim.GetPath()))
        if prim.IsA(UsdPhysics.Joint):
            joints.append(str(prim.GetPath()))

    if non_uniform_scale_risks:
        warnings.append(
            f"Found {len(non_uniform_scale_risks)} RigidBody/MeshCollider prim(s) with non-uniform scale; PhysX may distort or fail."
        )

    if colliders and guide_colliders < len(colliders):
        warnings.append(
            f"{len(colliders) - guide_colliders}/{len(colliders)} collider prim(s) do not have purpose='guide' (may render in viewport)."
        )

    body_info: List[Dict[str, Any]] = []
    bodies_without_colliders: List[str] = []
    bodies_without_mass: List[str] = []
    total_mass = 0.0

    for body in bodies:
        bpath = str(body.GetPath())
        mass = None
        if body.HasAPI(UsdPhysics.MassAPI):
            mass = UsdPhysics.MassAPI(body).GetMassAttr().Get()
        if mass is None or float(mass) <= 0.0:
            bodies_without_mass.append(bpath)
        else:
            total_mass += float(mass)

        child_colliders = [
            str(c.GetPath())
            for c in colliders
            if str(c.GetPath()) == bpath or str(c.GetPath()).startswith(bpath + "/")
        ]
        if not child_colliders:
            bodies_without_colliders.append(bpath)

        body_info.append(
            {
                "path": bpath,
                "mass_kg": float(mass) if mass is not None else None,
                "collider_count": len(child_colliders),
                "colliders": child_colliders,
            }
        )

    if bodies_without_colliders:
        errors.append(f"Rigid bodies missing colliders: {bodies_without_colliders}")
    if bodies_without_mass:
        warnings.append(f"Rigid bodies missing explicit positive MassAPI: {bodies_without_mass}")
    if not bodies:
        warnings.append("No UsdPhysics.RigidBodyAPI prims found (static prop or missing physics schema).")
    if not colliders:
        errors.append("No UsdPhysics.CollisionAPI prims found.")

    if expect_bodies is not None and len(bodies) != expect_bodies:
        errors.append(f"Expected {expect_bodies} rigid bodies, found {len(bodies)}.")
    if expect_colliders is not None and len(colliders) != expect_colliders:
        errors.append(f"Expected {expect_colliders} colliders, found {len(colliders)}.")

    deps = [str(d) for d in stage.GetRootLayer().GetCompositionAssetDependencies()]
    is_usdz = usd_path.suffix.lower() == ".usdz"
    broken_deps: List[str] = []
    abs_deps: List[str] = []
    if is_usdz and deps:
        warnings.append(f"USDZ package still lists external dependencies: {deps}")
    elif not is_usdz:
        base_dir = usd_path.parent
        for dep in deps:
            dp = Path(dep)
            if dp.is_absolute():
                abs_deps.append(dep)
                if not dp.exists():
                    broken_deps.append(dep)
            else:
                if not (base_dir / dp).exists():
                    broken_deps.append(dep)
        if abs_deps:
            warnings.append(f"Absolute dependency paths reduce portability: {abs_deps}")
        if broken_deps:
            errors.append(f"Broken asset dependencies: {broken_deps}")

    bbox_target = root if has_default_prim else stage.GetPseudoRoot()
    bbox_cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(),
        [UsdGeom.Tokens.default_, UsdGeom.Tokens.guide],
    )
    bbox = bbox_cache.ComputeWorldBound(bbox_target).ComputeAlignedRange()
    bmin = [round(float(v), 6) for v in bbox.GetMin()]
    bmax = [round(float(v), 6) for v in bbox.GetMax()]
    bsize = [round(float(v), 6) for v in bbox.GetSize()]

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return {
        "asset_path": str(usd_path),
        "status": status,
        "pass": len(errors) == 0,
        "stage_opens": True,
        "default_prim": str(root.GetPath()) if has_default_prim else None,
        "up_axis": up_axis,
        "meters_per_unit": meters_per_unit,
        "rigid_body_count": len(bodies),
        "collider_count": len(colliders),
        "guide_collider_count": guide_colliders,
        "visual_gprim_count": len(visual_prims),
        "articulation_count": len(articulations),
        "joint_count": len(joints),
        "total_explicit_mass_kg": round(total_mass, 6),
        "bbox_min_m": bmin,
        "bbox_max_m": bmax,
        "bbox_size_m": bsize,
        "composition_asset_dependencies": deps,
        "self_contained": len(deps) == 0,
        "non_uniform_scale_risks": non_uniform_scale_risks,
        "bodies": body_info,
        "warnings": warnings,
        "errors": errors,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Static SimReady validation for USD/USDZ assets.")
    ap.add_argument("usd", type=Path, help="Path to .usd / .usda / .usdc / .usdz")
    ap.add_argument("--out", type=Path, default=None, help="Output JSON report path")
    ap.add_argument("--expect-bodies", type=int, default=None, help="Expected rigid body count")
    ap.add_argument("--expect-colliders", type=int, default=None, help="Expected collider count")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on WARN as well as FAIL")
    args = ap.parse_args()

    report = inspect_usd(
        args.usd.resolve(),
        expect_bodies=args.expect_bodies,
        expect_colliders=args.expect_colliders,
    )

    if args.out is not None:
        out_path = args.out.resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())

    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    if report["status"] == "FAIL":
        return 1
    if args.strict and report["status"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
