"""Headless Isaac Sim render of a robot articulation at one or more joint poses.

Exports PNG views (no GUI) so a human can judge the pose. Written against
Isaac Sim 6.1 (python.sh), using stable 4.x+ core APIs.

Single-pose usage:
  ./vendor/isaac-sim-6.1.0/python.sh render_isaac_pose.py \
      --usd /path/robot.usd \
      --art /pebble_prima1_evt2/Geometry/base_link \
      --angles '{"left": [0,-60,-90,-90,60,0,0], "right": [0,-60,90,-90,-60,0,0]}' \
      --pose-name ready --out /tmp/isaac_out --views front f3q top

Batch multi-pose usage (avoids repeating the ~40 s startup per pose):
  ./vendor/isaac-sim-6.1.0/python.sh render_isaac_pose.py \
      --usd /path/robot.usd \
      --art /pebble_prima1_evt2/Geometry/base_link \
      --poses '{"init": "keep_init", "ready": {"left":[...],"right":[...]}}' \
      --out /tmp/isaac_out --views front f3q top right_side

  # Or render only the pose baked in the USD (no joint override):
  ... --pose-name init --keep-init

Angles are DEGREES, in the USD's own joint convention, keys = side prefix.
Uses <side>_arm_Joint1..7 by default; override with --joint-pattern '{side}_arm_Joint{i}'.
"""
import argparse
import json
import math
import os
import sys


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument('--usd', required=True)
    ap.add_argument('--art', required=True,
                    help='articulation root prim path, e.g. /robot/Geometry/base_link')
    ap.add_argument('--angles', default=None,
                    help='JSON string or path to JSON file: {"left":[7 deg], "right":[7 deg]}')
    ap.add_argument('--poses', default=None,
                    help='Batch JSON string/file mapping pose_name -> {"left":[...],"right":[...]} or "keep_init"')
    ap.add_argument('--pose-name', default='pose')
    ap.add_argument('--out', default=os.path.join(os.getcwd(), 'isaac_out'))
    ap.add_argument('--views', nargs='+',
                    default=['front', 'f3q', 'top', 'right_side'])
    ap.add_argument('--keep-init', action='store_true',
                    help='do not touch joints (render the pose baked into the USD)')
    ap.add_argument('--include-init', action='store_true',
                    help='also render the baked USD init pose (as "init") before commanded poses')
    ap.add_argument('--zero-joints', nargs='*', default=['waist_joint', 'head_yaw_joint'],
                    help='extra joints forced to 0 (set to empty list to disable)')
    ap.add_argument('--joint-pattern', default='{side}_arm_Joint{i}')
    ap.add_argument('--target', nargs=3, type=float, default=[0.28, 0.0, 1.05],
                    help='camera aim point (world XYZ)')
    ap.add_argument('--dist', type=float, default=None,
                    help='camera distance; default per view preset')
    ap.add_argument('--focal', type=float, default=30.0, help='focal length in mm')
    ap.add_argument('--width', type=int, default=1280)
    ap.add_argument('--height', type=int, default=720)
    ap.add_argument('--steps', type=int, default=90, help='physics steps to settle')
    ap.add_argument('--no-ground', action='store_true')
    ap.add_argument('--quiet-kit', action='store_true', default=True)
    return ap.parse_args()


# unit vector from target to eye, and the default distance for that shot
VIEW_PRESETS = {
    'front':      ((1.0, 0.0, 0.03), 4.3),
    'f3q':        ((0.66, 0.60, 0.44), 4.3),
    'f3q_left':   ((0.66, -0.60, 0.44), 4.3),
    'right_side': ((0.0, -1.0, 0.03), 4.3),
    'left_side':  ((0.0, 1.0, 0.03), 4.3),
    'top':        ((0.0, 0.0, 1.0), 2.3),
    'head':       ((0.55, 0.25, 0.80), 1.4),
}


def load_json_spec(spec):
    if spec is None:
        return None
    if os.path.exists(spec):
        with open(spec, encoding='utf-8') as f:
            return json.load(f)
    return json.loads(spec)


def build_pose_schedule(args):
    """Return ordered list of (pose_name, angles_dict_or_None_for_init)."""
    schedule = []
    if args.include_init:
        schedule.append(('init', None))
    if args.poses is not None:
        poses_map = load_json_spec(args.poses)
        for pname, spec in poses_map.items():
            if spec is None or spec == 'keep_init':
                schedule.append((pname, None))
            else:
                schedule.append((pname, spec))
    elif args.keep_init:
        schedule.append((args.pose_name, None))
    elif args.angles is not None:
        schedule.append((args.pose_name, load_json_spec(args.angles)))
    else:
        sys.exit('ERROR: pass --angles JSON, --poses JSON, or --keep-init')
    return schedule


def main():
    args = parse_args()
    schedule = build_pose_schedule(args)
    for vname in args.views:
        if vname not in VIEW_PRESETS:
            sys.exit(f'ERROR: unknown view {vname}; known={list(VIEW_PRESETS)}')

    from isaacsim import SimulationApp
    app = SimulationApp({
        'headless': True,
        'renderer': 'RayTracedLighting',
        'width': args.width,
        'height': args.height,
        'anti_aliasing': 4,
        'create_new_stage': True,
    })

    import numpy as np
    import omni.usd
    import omni.replicator.core as rep
    from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade
    from isaacsim.core.api import World
    from isaacsim.core.prims import Articulation
    from PIL import Image

    os.makedirs(args.out, exist_ok=True)
    ctx = omni.usd.get_context()
    if not ctx.open_stage(os.path.abspath(args.usd)):
        sys.exit(f'ERROR: failed to open {args.usd}')
    stage = ctx.get_stage()

    UsdLux.DomeLight.Define(stage, '/World/DomeLight').CreateIntensityAttr(450.0)
    key = UsdLux.DistantLight.Define(stage, '/World/KeyLight')
    key.CreateIntensityAttr(1400.0)
    key.CreateAngleAttr(8.0)
    UsdGeom.Xformable(key).AddRotateXYZOp().Set(Gf.Vec3f(48.0, 0.0, 28.0))
    fill = UsdLux.DistantLight.Define(stage, '/World/FillLight')
    fill.CreateIntensityAttr(400.0)
    UsdGeom.Xformable(fill).AddRotateXYZOp().Set(Gf.Vec3f(70.0, 0.0, 200.0))

    if not args.no_ground:
        ground = UsdGeom.Mesh.Define(stage, '/World/Ground')
        ground.CreatePointsAttr([Gf.Vec3f(x, y, 0) for x, y in
                                 ((-4, -4), (4, -4), (4, 4), (-4, 4))])
        ground.CreateFaceVertexCountsAttr([4])
        ground.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
        ground.CreateDoubleSidedAttr(True)
        mat = UsdShade.Material.Define(stage, '/World/GroundMat')
        sh = UsdShade.Shader.Define(stage, '/World/GroundMat/Surface')
        sh.CreateIdAttr('UsdPreviewSurface')
        sh.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.16, 0.17, 0.19))
        sh.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.85)
        mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), 'surface')
        UsdShade.MaterialBindingAPI.Apply(ground.GetPrim()).Bind(mat)

    world = World(physics_dt=1.0 / 120.0, rendering_dt=1.0 / 60.0)
    world.get_physics_context().set_gravity(0.0)  # keep a commanded pose from sagging
    world.reset()

    art = Articulation(prim_paths_expr=args.art, name='robot')
    art.initialize()
    # IMPORTANT: dof_names (movable, 63) != joint_names (incl. fixed, 85).
    dof_names = list(art.dof_names)
    idx = {n: i for i, n in enumerate(dof_names)}
    init_q = np.array(art.get_joint_positions(), dtype=np.float64).reshape(-1).copy()

    def set_cam_lookat(cam_prim, eye, target):
        up = Gf.Vec3d(0, 0, 1)
        fwd = Gf.Vec3d(*[float(target[i] - eye[i]) for i in range(3)])
        if abs(float(fwd.GetNormalized()[2])) > 0.95:  # straight down: +Z up is degenerate
            up = Gf.Vec3d(0, 1, 0)
        view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), up)
        xf = UsdGeom.Xformable(cam_prim)
        xf.ClearXformOpOrder()
        xf.AddTransformOp().Set(view.GetInverse())

    cam_path = '/World/RenderCam'
    cam = UsdGeom.Camera.Define(stage, cam_path)
    cam.CreateFocalLengthAttr(float(args.focal))
    cam.CreateHorizontalApertureAttr(20.955)
    # vertical aperture MUST match the aspect ratio or the shot is cropped
    cam.CreateVerticalApertureAttr(20.955 * args.height / args.width)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.02, 40.0))

    rp = rep.create.render_product(cam_path, (args.width, args.height))
    annot = rep.AnnotatorRegistry.get_annotator('rgb')
    annot.attach([rp])

    target = list(args.target)
    for pose_name, angles in schedule:
        q = init_q.copy()
        if angles is not None:
            for side, deg in angles.items():
                for i, v in enumerate(deg, 1):
                    name = args.joint_pattern.format(side=side, i=i)
                    if name not in idx:
                        sys.exit(f'ERROR: joint {name} not in DOF list; have={dof_names[:12]}...')
                    q[idx[name]] = math.radians(float(v))
            for name in args.zero_joints:
                if name in idx:
                    q[idx[name]] = 0.0

        art.set_joint_positions(q.reshape(1, -1))
        art.set_joint_position_targets(q.reshape(1, -1))  # drives would pull back otherwise
        for _ in range(args.steps):
            world.step(render=False)

        got = np.asarray(art.get_joint_positions()).reshape(-1)
        sides_to_report = list(angles.keys()) if angles else [
            s for s in ('left', 'right')
            if args.joint_pattern.format(side=s, i=1) in idx
        ]
        resolved = {
            s: [round(math.degrees(got[idx[args.joint_pattern.format(side=s, i=i)]]), 3)
                for i in range(1, 8)
                if args.joint_pattern.format(side=s, i=i) in idx]
            for s in sides_to_report
        }
        print('RESOLVED_DEG', pose_name, json.dumps(resolved), flush=True)

        for vname in args.views:
            direction, default_dist = VIEW_PRESETS[vname]
            dist = args.dist or default_dist
            eye = [target[i] + dist * direction[i] for i in range(3)]
            set_cam_lookat(cam, eye, target)
            for _ in range(5):
                rep.orchestrator.step(rt_subframes=16, delta_time=0.0, pause_timeline=True)
            rgb = np.asarray(annot.get_data())
            if rgb.ndim == 3 and rgb.shape[-1] >= 3:
                rgb = rgb[..., :3]
            out = os.path.join(args.out, f'{pose_name}_{vname}.png')
            Image.fromarray(rgb.astype(np.uint8)).save(out)
            mean_val = round(float(rgb.mean()), 1)
            print('SAVED', out, rgb.shape, 'mean', mean_val, flush=True)
            if mean_val < 5.0 or mean_val > 250.0:
                print(f'WARN: {out} has suspicious pixel mean={mean_val} (black or blown-out frame)', flush=True)

    try:
        annot.detach()
        rp.destroy()
    except Exception:
        pass
    app.close()


if __name__ == '__main__':
    main()
