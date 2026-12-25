"""Headless USD asset or scene preview, using bounds to frame the requested prim."""
import argparse
import math
import os
import sys

from framing import fit_camera


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--usd', required=True, help='USD stage to open')
    p.add_argument('--prim', default=None, help='Target prim path to frame; default is entire stage')
    p.add_argument('--out', required=True, help='Output directory for PNG views')
    p.add_argument('--views', nargs='+', choices=['front', 'side', 'top', 'three-quarter'], default=['three-quarter', 'front', 'top'])
    p.add_argument('--width', type=int, default=1280)
    p.add_argument('--height', type=int, default=720)
    p.add_argument('--fov', type=float, default=40, help='Vertical field of view in degrees')
    p.add_argument('--margin', type=float, default=1.2, help='Framing margin, greater than 1')
    p.add_argument('--no-light', action='store_true', help='Use existing stage lighting only')
    args = p.parse_args()
    if args.width < 1 or args.height < 1 or not 0 < args.fov < 180 or args.margin <= 1:
        p.error('width/height must be positive, fov must be between 0 and 180, margin must exceed 1')
    return args


def main():
    args = parse_args()
    from isaacsim import SimulationApp
    app = SimulationApp({'headless': True, 'width': args.width, 'height': args.height})
    try:
        import numpy as np
        import omni.usd
        import omni.replicator.core as rep
        from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux
        from PIL import Image

        context = omni.usd.get_context()
        if not context.open_stage(os.path.abspath(args.usd)):
            raise RuntimeError('Could not open USD stage: ' + args.usd)
        stage = context.get_stage()
        prim = stage.GetPrimAtPath(args.prim) if args.prim else stage.GetPseudoRoot()
        if args.prim and not prim:
            raise ValueError('Prim not found: ' + args.prim)
        time = Usd.TimeCode.Default()
        bbox = UsdGeom.BBoxCache(time, [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.proxy], useExtentsHint=True)
        bound = bbox.ComputeWorldBound(prim).ComputeAlignedRange()
        if bound.IsEmpty():
            raise ValueError('Target has no visible geometry bounds: ' + str(prim.GetPath()))
        low, high = tuple(bound.GetMin()), tuple(bound.GetMax())
        up_axis = str(UsdGeom.GetStageUpAxis(stage)).upper()
        if up_axis not in ('Y', 'Z'):
            raise ValueError('Unsupported stage up axis: ' + up_axis)
        print('BOUNDS', prim.GetPath(), low, high, 'up_axis', up_axis, 'meters_per_unit', UsdGeom.GetStageMetersPerUnit(stage), flush=True)

        # Session-layer edits leave the source asset untouched.
        stage.SetEditTarget(stage.GetSessionLayer())
        root_path = '/__CodexPreview'
        suffix = 0
        while stage.GetPrimAtPath(root_path):
            suffix += 1
            root_path = '/__CodexPreview_' + str(suffix)
        UsdGeom.Xform.Define(stage, root_path)
        if not args.no_light:
            UsdLux.DomeLight.Define(stage, root_path + '/DomeLight').CreateIntensityAttr(500.0)
        cam_path = root_path + '/Camera'
        cam = UsdGeom.Camera.Define(stage, cam_path)
        aperture = 20.955
        cam.CreateVerticalApertureAttr(aperture)
        cam.CreateHorizontalApertureAttr(aperture * args.width / args.height)
        cam.CreateFocalLengthAttr(aperture / (2 * math.tan(math.radians(args.fov) / 2)))
        cam_transform = UsdGeom.Xformable(cam).AddTransformOp()
        rp = rep.create.render_product(cam_path, (args.width, args.height))
        annot = rep.AnnotatorRegistry.get_annotator('rgb')
        annot.attach([rp])
        os.makedirs(args.out, exist_ok=True)
        directions = {'front': (1, 0, 0), 'side': (0, 1, 0), 'top': (0, 0, 1), 'three-quarter': (1, 1, 0.7)}
        if up_axis == 'Y':
            directions = {'front': (0, 0, 1), 'side': (1, 0, 0), 'top': (0, 1, 0), 'three-quarter': (1, 0.7, 1)}
        for name in args.views:
            eye, target, up, near, far = fit_camera(low, high, directions[name], args.width / args.height, args.fov, up_axis, args.margin)
            cam.CreateClippingRangeAttr(Gf.Vec2f(near, far))
            matrix = Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye), Gf.Vec3d(*target), Gf.Vec3d(*up))
            cam_transform.Set(matrix.GetInverse())
            for _ in range(5):
                rep.orchestrator.step(rt_subframes=16, delta_time=0.0, pause_timeline=True)
            rgb = np.asarray(annot.get_data())
            if rgb.ndim != 3 or rgb.shape[-1] < 3:
                raise RuntimeError(f'Invalid RGB capture for {name}: shape {rgb.shape}')
            output = os.path.join(args.out, name + '.png')
            Image.fromarray(rgb[..., :3].astype(np.uint8)).save(output)
            print('SAVED', output, 'mean', round(float(rgb[..., :3].mean()), 1), flush=True)
        annot.detach()
        rp.destroy()
    finally:
        app.close()


if __name__ == '__main__':
    main()
