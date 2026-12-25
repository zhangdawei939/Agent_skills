#!/usr/bin/env python3
"""Assemble a standardized SimReady asset delivery bundle:

<bundle_dir>/
  manifest.json
  README.md
  asset/{mjcf,usd}/
  preview/
  reports/{summary.json, ...}

Zero external dependencies (Python stdlib only).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


def _copy_entry(src: Path, dest_dir: Path) -> List[str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied: List[str] = []
    if src.is_dir():
        target = dest_dir / src.name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(src, target)
        for p in sorted(target.rglob("*")):
            if p.is_file():
                copied.append(str(p))
    elif src.is_file():
        target = dest_dir / src.name
        shutil.copy2(src, target)
        copied.append(str(target))
    else:
        raise FileNotFoundError(f"Source path not found: {src}")
    return copied


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _eval_report_status(data: Dict[str, Any]) -> str:
    if "status" in data and isinstance(data["status"], str):
        st = data["status"].upper()
        if st in {"PASS", "WARN", "CHECK", "FAIL"}:
            return "WARN" if st == "CHECK" else st
    if "pass" in data:
        return "PASS" if data["pass"] else "FAIL"
    if "all_core_tests_pass" in data:
        return "PASS" if data["all_core_tests_pass"] else "FAIL"
    return "WARN"


def main() -> int:
    ap = argparse.ArgumentParser(description="Package a SimReady standard delivery bundle.")
    ap.add_argument("--name", required=True, help="Asset name (e.g. sugar_box_stack)")
    ap.add_argument("--version", default="1.0.0", help="Asset semantic version")
    ap.add_argument("--target-engine", required=True, choices=["mujoco", "isaac", "both"])
    ap.add_argument("--out-dir", required=True, type=Path, help="Output bundle directory")
    ap.add_argument("--mjcf", nargs="*", type=Path, default=[], help="MJCF files or directories")
    ap.add_argument("--usd", nargs="*", type=Path, default=[], help="USD/USDZ files or directories")
    ap.add_argument("--preview", nargs="*", type=Path, default=[], help="Preview PNG/GIF/MP4 files")
    ap.add_argument("--mujoco-report", type=Path, default=None, help="Tier 1 MuJoCo report JSON")
    ap.add_argument("--usd-report", type=Path, default=None, help="Tier 2a USD static audit JSON")
    ap.add_argument("--isaac-report", type=Path, default=None, help="Tier 2b Isaac Sim audit JSON")
    ap.add_argument("--extra-report", nargs="*", type=Path, default=[], help="Extra report files")
    ap.add_argument("--description", default="", help="Short asset description for README.md")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite existing out-dir")
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    if out_dir.exists():
        if not args.overwrite:
            print(f"ERROR: out-dir exists ({out_dir}); pass --overwrite to replace.", file=sys.stderr)
            return 2
        shutil.rmtree(out_dir)

    (out_dir / "asset").mkdir(parents=True, exist_ok=True)
    (out_dir / "preview").mkdir(parents=True, exist_ok=True)
    (out_dir / "reports").mkdir(parents=True, exist_ok=True)

    rel = lambda p: str(Path(p).resolve().relative_to(out_dir))

    mjcf_files: List[str] = []
    for item in args.mjcf:
        mjcf_files.extend(rel(p) for p in _copy_entry(item.resolve(), out_dir / "asset" / "mjcf"))

    usd_files: List[str] = []
    for item in args.usd:
        usd_files.extend(rel(p) for p in _copy_entry(item.resolve(), out_dir / "asset" / "usd"))

    preview_files: List[str] = []
    for item in args.preview:
        preview_files.extend(rel(p) for p in _copy_entry(item.resolve(), out_dir / "preview"))

    report_files: List[str] = []
    warnings: List[str] = []
    errors: List[str] = []
    missing_required: List[str] = []
    gates: Dict[str, Any] = {}

    need_mjcf = args.target_engine in {"mujoco", "both"}
    need_isaac = args.target_engine in {"isaac", "both"}

    if need_mjcf and not mjcf_files:
        missing_required.append("asset/mjcf")
    if need_isaac and not usd_files:
        missing_required.append("asset/usd")

    # Tier 1 MuJoCo (recommended/required baseline fast-fail)
    if args.mujoco_report and args.mujoco_report.exists():
        dst = out_dir / "reports" / "mujoco_audit.json"
        shutil.copy2(args.mujoco_report.resolve(), dst)
        report_files.append(rel(dst))
        mj_data = _read_json(dst)
        mj_status = _eval_report_status(mj_data)
        gates["tier1_mujoco"] = {"status": mj_status, "required": True, "report": rel(dst)}
        if mj_status == "FAIL":
            errors.append("Tier 1 MuJoCo audit failed.")
        elif mj_status == "WARN":
            warnings.append("Tier 1 MuJoCo audit has warnings/checks; inspect reports/mujoco_audit.json.")
    else:
        missing_required.append("reports/mujoco_audit.json")
        gates["tier1_mujoco"] = {"status": "MISSING", "required": True}

    # Tier 2a USD static
    usd_meta: Dict[str, Any] = {}
    if need_isaac:
        if args.usd_report and args.usd_report.exists():
            dst = out_dir / "reports" / "usd_static_audit.json"
            shutil.copy2(args.usd_report.resolve(), dst)
            report_files.append(rel(dst))
            usd_meta = _read_json(dst)
            u_status = _eval_report_status(usd_meta)
            gates["tier2a_usd_static"] = {"status": u_status, "required": True, "report": rel(dst)}
            if u_status == "FAIL":
                errors.append("Tier 2a USD static validation failed.")
            elif u_status == "WARN":
                warnings.extend(usd_meta.get("warnings", ["Tier 2a USD static validation has warnings."]))
        else:
            missing_required.append("reports/usd_static_audit.json")
            gates["tier2a_usd_static"] = {"status": "MISSING", "required": True}

        if args.isaac_report and args.isaac_report.exists():
            dst = out_dir / "reports" / "isaac_audit.json"
            shutil.copy2(args.isaac_report.resolve(), dst)
            report_files.append(rel(dst))
            is_data = _read_json(dst)
            i_status = _eval_report_status(is_data)
            gates["tier2b_isaac_sim"] = {"status": i_status, "required": True, "report": rel(dst)}
            if i_status == "FAIL":
                errors.append("Tier 2b Isaac Sim verification failed.")
            elif i_status == "WARN":
                warnings.extend(is_data.get("warnings", ["Tier 2b Isaac Sim verification has warnings."]))
        else:
            missing_required.append("reports/isaac_audit.json")
            gates["tier2b_isaac_sim"] = {"status": "MISSING", "required": True}

    for extra in args.extra_report:
        report_files.extend(rel(p) for p in _copy_entry(extra.resolve(), out_dir / "reports"))

    has_vis_col = any("visual_vs_collision" in Path(p).name.lower() for p in preview_files)
    if not preview_files:
        missing_required.append("preview/*")
        gates["preview_bundle"] = {"status": "MISSING", "required": True, "has_visual_vs_collision": False}
    elif not has_vis_col:
        warnings.append("Missing preview/visual_vs_collision* overlay image for human inspection.")
        gates["preview_bundle"] = {"status": "WARN", "required": True, "has_visual_vs_collision": False}
    else:
        gates["preview_bundle"] = {"status": "PASS", "required": True, "has_visual_vs_collision": True}

    if errors:
        overall = "FAIL"
    elif missing_required:
        overall = "INCOMPLETE"
    elif warnings:
        overall = "WARN"
    else:
        overall = "PASS"

    summary = {
        "asset_name": args.name,
        "version": args.version,
        "target_engine": args.target_engine,
        "overall_status": overall,
        "gates": gates,
        "missing_required": missing_required,
        "warnings": warnings,
        "errors": errors,
    }
    summary_path = out_dir / "reports" / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report_files.insert(0, rel(summary_path))

    manifest = {
        "schema_version": "1.0",
        "asset_name": args.name,
        "version": args.version,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_engine": args.target_engine,
        "overall_status": overall,
        "source_of_truth": "blender + asset_spec",
        "assets": {
            "mjcf": mjcf_files,
            "usd": usd_files,
        },
        "previews": preview_files,
        "reports": report_files,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    lines = [
        f"# {args.name} (v{args.version})",
        "",
        f"- **Target Engine**: `{args.target_engine}`",
        f"- **Overall Status**: `{overall}`",
    ]
    if args.description:
        lines.extend(["", args.description])
    if usd_meta:
        lines.extend(
            [
                "",
                "## USD Specs",
                f"- `upAxis`: `{usd_meta.get('up_axis')}`, `metersPerUnit`: `{usd_meta.get('meters_per_unit')}`",
                f"- Rigid bodies: `{usd_meta.get('rigid_body_count')}`, Colliders: `{usd_meta.get('collider_count')}`",
                f"- Bounding box (m): `{usd_meta.get('bbox_size_m')}`",
                f"- Explicit mass (kg): `{usd_meta.get('total_explicit_mass_kg')}`",
            ]
        )
    lines.extend(["", "## Gate Summary"])
    for k, v in gates.items():
        lines.append(f"- `{k}`: `{v.get('status')}`")
    if missing_required:
        lines.extend(["", "## Missing Required", *[f"- {m}" for m in missing_required]])
    if warnings:
        lines.extend(["", "## Warnings", *[f"- {w}" for w in warnings]])
    if errors:
        lines.extend(["", "## Errors", *[f"- {e}" for e in errors]])

    (out_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
    return 0 if overall in {"PASS", "WARN"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
