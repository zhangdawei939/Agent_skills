"""Offscreen URDF + VTK forward-kinematics pose renderer and clearance checker.

Works both as a CLI tool (matching render_isaac_pose.py flags) and as an
importable Python module for fast hypothesis sweeps (< 1 s per view).
Automatically uses OpenGL vtkRenderWindow when an X11 DISPLAY is reachable,
and falls back to a NumPy/Pillow painter-algorithm rasterizer on VTK polydata when
running in a pure headless / container / sandbox environment without X11.

CLI Usage:
  python3 render_urdf_pose.py \
      --urdf /path/to/robot.urdf \
      --angles '{"left":[0,-60,-90,-90,60,0,0], "right":[0,-60,90,-90,-60,0,0]}' \
      --pose-name ready --out /tmp/urdf_out --views front f3q top left_side

  # Batch multiple poses in one call:
  python3 render_urdf_pose.py \
      --urdf /path/to/robot.urdf \
      --poses '{"ready": {"left":[...],"right":[...]}, "zero": {"left":[0,0,0,0,0,0,0],"right":[0,0,0,0,0,0,0]}}' \
      --out /tmp/urdf_out --views front top

Library Usage:
  from render_urdf_pose import URDF, build, q_of, render, VIEWS, clearance
  u = URDF('/path/to/robot.urdf')
  q = q_of({'left': [0, -60, -90, -90, 60, 0, 0], 'right': [0, -60, 90, -90, -60, 0, 0]})
  render(lambda ren: build(ren, q, u), '/tmp/ready_front.png', *VIEWS['front'])
"""
import argparse
import json
import math
import os
import socket
import sys
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import vtk
from vtk.util.numpy_support import vtk_to_numpy

# Camera presets: (camera_eye, focal_point, vertical_fov_deg)
VIEWS = {
    'front':      ((2.75, 0.00, 1.45), (0.02, 0.00, 1.06), 24.0),
    'f3q':        ((2.35, 2.05, 1.62), (0.04, 0.00, 1.04), 26.0),
    'f3q_left':   ((2.35, -2.05, 1.62), (0.04, 0.00, 1.04), 26.0),
    'top':        ((0.28, 0.00, 3.50), (0.10, 0.00, 1.00), 26.0),
    'left_side':  ((0.05, 2.95, 1.35), (0.05, 0.00, 1.05), 26.0),
    'right_side': ((0.05, -2.95, 1.35), (0.05, 0.00, 1.05), 26.0),
}

# Reference pose library (degrees, URDF / legacy v3.1 convention)
CASES = {
    'ready': {
        'left':  [-0.012, -60.009, -90.049, -90.000,  60.029, 0.000, 0.009],
        'right': [ 0.007, -60.008,  89.999, -89.991, -59.977, 0.005, 0.002],
    },
    'grasp_fixed': {
        'left':  [-32.090, -90.000, -90.050, -70.080, -18.900, 13.210, -48.760],
        'right': [ -8.370, -90.000,  90.040, -98.090, -22.490, 11.520,  35.430],
    },
    'v3_1_pos_init': {
        'left':  [-42.972, -89.954, -91.673, -51.566,  91.673, 0.0, 0.0],
        'right': [ 42.972, -89.954,  91.673, -51.566, -91.673, 0.0, 0.0],
    },
}


def _rpy_matrix(r, p, y):
    cr, sr = math.cos(r), math.sin(r)
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(y), math.sin(y)
    return np.array([
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp,     cp * sr,                cp * cr],
    ], dtype=np.float64)


def _axis_angle_matrix(axis, theta):
    a = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(a)
    if norm < 1e-12 or abs(theta) < 1e-12:
        return np.eye(3, dtype=np.float64)
    x, y, z = a / norm
    c, s = math.cos(theta), math.sin(theta)
    C = 1.0 - c
    return np.array([
        [x * x * C + c,     x * y * C - z * s, x * z * C + y * s],
        [y * x * C + z * s, y * y * C + c,     y * z * C - x * s],
        [z * x * C - y * s, z * y * C + x * s, z * z * C + c],
    ], dtype=np.float64)


def _make_tf(xyz, rpy):
    T = np.eye(4, dtype=np.float64)
    T[:3, :3] = _rpy_matrix(*rpy)
    T[:3, 3] = xyz
    return T


def _infer_pkg_root(urdf_path):
    """Infer ROS package root by walking up from urdf_path looking for package.xml or meshes/."""
    cur = os.path.abspath(os.path.dirname(urdf_path))
    for _ in range(5):
        if os.path.exists(os.path.join(cur, 'package.xml')) or os.path.isdir(os.path.join(cur, 'meshes')):
            return cur + '/'
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.abspath(os.path.dirname(urdf_path)) + '/'


class URDF:
    """Lightweight URDF parser + exact FK + VTK mesh cache."""

    def __init__(self, urdf_path, pkg_root=None):
        self.urdf_path = os.path.abspath(urdf_path)
        self.pkg_root = pkg_root or _infer_pkg_root(self.urdf_path)
        if not self.pkg_root.endswith('/'):
            self.pkg_root += '/'

        tree = ET.parse(self.urdf_path)
        root = tree.getroot()
        self.name = root.get('name', 'robot')
        self.links = {}
        self.joints = {}
        self.children = {}
        child_set = set()

        for link_el in root.findall('link'):
            lname = link_el.get('name')
            visuals = []
            for vis in link_el.findall('visual'):
                orig = vis.find('origin')
                xyz = [float(x) for x in orig.get('xyz', '0 0 0').split()] if orig is not None else [0.0, 0.0, 0.0]
                rpy = [float(x) for x in orig.get('rpy', '0 0 0').split()] if orig is not None else [0.0, 0.0, 0.0]
                mesh_el = vis.find('geometry/mesh')
                if mesh_el is not None and mesh_el.get('filename'):
                    fn = self.resolve_mesh(mesh_el.get('filename'))
                    scale = [float(x) for x in mesh_el.get('scale', '1 1 1').split()]
                    visuals.append((_make_tf(xyz, rpy), fn, scale))
            self.links[lname] = visuals

        for j_el in root.findall('joint'):
            jname = j_el.get('name')
            jtype = j_el.get('type', 'fixed')
            parent = j_el.find('parent').get('link')
            child = j_el.find('child').get('link')
            orig = j_el.find('origin')
            xyz = [float(x) for x in orig.get('xyz', '0 0 0').split()] if orig is not None else [0.0, 0.0, 0.0]
            rpy = [float(x) for x in orig.get('rpy', '0 0 0').split()] if orig is not None else [0.0, 0.0, 0.0]
            axis_el = j_el.find('axis')
            axis = [float(x) for x in axis_el.get('xyz', '1 0 0').split()] if axis_el is not None else [1.0, 0.0, 0.0]
            jinfo = {
                'name': jname,
                'type': jtype,
                'parent': parent,
                'child': child,
                'origin': _make_tf(xyz, rpy),
                'axis': np.asarray(axis, dtype=np.float64),
            }
            self.joints[jname] = jinfo
            self.children.setdefault(parent, []).append(jinfo)
            child_set.add(child)

        roots = [l for l in self.links if l not in child_set]
        self.root_link = roots[0] if roots else 'base_link'
        self._mesh_cache = {}

    def resolve_mesh(self, uri):
        if uri.startswith('package://'):
            rest = uri[len('package://'):]
            slash = rest.find('/')
            rel = rest[slash + 1:] if slash >= 0 else rest
            return os.path.join(self.pkg_root, rel)
        if os.path.isabs(uri):
            return uri
        return os.path.join(os.path.dirname(self.urdf_path), uri)

    def load_polydata(self, path, max_polys=25000):
        key = (path, max_polys)
        if key in self._mesh_cache:
            return self._mesh_cache[key]
        if not os.path.exists(path):
            raise FileNotFoundError(f'Visual mesh not found: {path}')
        if not path.lower().endswith('.stl'):
            raise ValueError(f'Only STL visual meshes are supported: {path}')
        reader = vtk.vtkSTLReader()
        reader.SetFileName(path)
        reader.Update()
        poly = reader.GetOutput()
        if max_polys and poly.GetNumberOfPolys() > max_polys:
            tri = vtk.vtkTriangleFilter()
            tri.SetInputData(poly)
            dec = vtk.vtkQuadricDecimation()
            dec.SetInputConnection(tri.GetOutputPort())
            dec.SetTargetReduction(1.0 - float(max_polys) / poly.GetNumberOfPolys())
            dec.Update()
            poly = dec.GetOutput()
        else:
            tri = vtk.vtkTriangleFilter()
            tri.SetInputData(poly)
            tri.Update()
            poly = tri.GetOutput()
        norms = vtk.vtkPolyDataNormals()
        norms.SetInputData(poly)
        norms.ComputePointNormalsOn()
        norms.ComputeCellNormalsOn()
        norms.Update()
        poly = norms.GetOutput()
        self._mesh_cache[key] = poly
        return poly

    def fk(self, q=None):
        """Compute world 4x4 transform for every link given joint dict q (in radians)."""
        q = q or {}
        T_world = {self.root_link: np.eye(4, dtype=np.float64)}
        stack = [self.root_link]
        while stack:
            parent = stack.pop()
            Tp = T_world[parent]
            for j in self.children.get(parent, []):
                val = float(q.get(j['name'], 0.0))
                Tj = j['origin'].copy()
                if j['type'] in ('revolute', 'continuous') and abs(val) > 0.0:
                    R = np.eye(4, dtype=np.float64)
                    R[:3, :3] = _axis_angle_matrix(j['axis'], val)
                    Tj = Tj @ R
                elif j['type'] == 'prismatic' and abs(val) > 0.0:
                    P = np.eye(4, dtype=np.float64)
                    P[:3, 3] = j['axis'] * val
                    Tj = Tj @ P
                T_world[j['child']] = Tp @ Tj
                stack.append(j['child'])
        # Synthesize convenience palm frames if hand base links exist
        for side in ('left', 'right'):
            hb = f'{side}_hand_base_link'
            if hb in T_world and f'{side}_hand_palm' not in T_world:
                offset = np.eye(4, dtype=np.float64)
                offset[:3, 3] = [0.0, 0.0, 0.08]
                T_world[f'{side}_hand_palm'] = T_world[hb] @ offset
        return T_world


def q_of(deg_by_side, joint_pattern='{side}_arm_Joint{i}', extra_rad=None):
    """Convert {'left': [7 deg], 'right': [7 deg]} into a radian joint dict for URDF.fk()."""
    q = dict(extra_rad or {})
    for side, degs in deg_by_side.items():
        for i, d in enumerate(degs, 1):
            q[joint_pattern.format(side=side, i=i)] = math.radians(float(d))
    return q


def _transform_polydata(poly, T, scale=(1.0, 1.0, 1.0)):
    M = np.asarray(T, dtype=np.float64).copy()
    M[:3, 0] *= scale[0]
    M[:3, 1] *= scale[1]
    M[:3, 2] *= scale[2]
    vmat = vtk.vtkMatrix4x4()
    for r in range(4):
        for c in range(4):
            vmat.SetElement(r, c, float(M[r, c]))
    tf = vtk.vtkTransform()
    tf.SetMatrix(vmat)
    f = vtk.vtkTransformPolyDataFilter()
    f.SetInputData(poly)
    f.SetTransform(tf)
    f.Update()
    return f.GetOutput()


def clearance(urdf, T_world, link_a, link_b, max_polys=15000):
    """Signed minimum distance (meters) from link_a visual vertices to link_b visual mesh."""
    vis_a = urdf.links.get(link_a, [])
    vis_b = urdf.links.get(link_b, [])
    if not vis_a or not vis_b:
        raise ValueError(f'Missing visual mesh for {link_a} or {link_b}')
    pa = _transform_polydata(urdf.load_polydata(vis_a[0][1], max_polys), T_world[link_a] @ vis_a[0][0], vis_a[0][2])
    pb = _transform_polydata(urdf.load_polydata(vis_b[0][1], max_polys), T_world[link_b] @ vis_b[0][0], vis_b[0][2])
    imp = vtk.vtkImplicitPolyDataDistance()
    imp.SetInput(pb)
    pts = vtk_to_numpy(pa.GetPoints().GetData())
    return float(min(imp.EvaluateFunction(p) for p in pts))


class SceneCollector:
    """Collects link meshes, markers, and axes for either VTK OpenGL or software Z-buffer rendering."""

    def __init__(self, urdf=None):
        self.urdf = urdf
        self.items = []  # list of (polydata_in_world, rgb_0_to_1, opacity)

    def add_polydata_world(self, poly_world, color, opacity=1.0):
        if poly_world is not None and poly_world.GetNumberOfPolys() > 0:
            self.items.append((poly_world, tuple(float(c) for c in color), float(opacity)))


def add_link(ren, link_name, T_link, color=(0.82, 0.84, 0.88), opacity=1.0, urdf=None, max_polys=18000):
    u = urdf or getattr(ren, 'urdf', None) or U
    if u is None or link_name not in u.links:
        return
    for T_vis, mesh_path, scale in u.links[link_name]:
        poly = u.load_polydata(mesh_path, max_polys=max_polys)
        if poly is None:
            continue
        pw = _transform_polydata(poly, T_link @ T_vis, scale)
        if isinstance(ren, SceneCollector):
            ren.add_polydata_world(pw, color, opacity)
        else:
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputData(pw)
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(*color)
            actor.GetProperty().SetOpacity(opacity)
            ren.AddActor(actor)


def add_marker(ren, pos, color=(0.95, 0.25, 0.20), r=0.022):
    sph = vtk.vtkSphereSource()
    sph.SetCenter(*[float(x) for x in pos])
    sph.SetRadius(float(r))
    sph.SetThetaResolution(18)
    sph.SetPhiResolution(18)
    sph.Update()
    if isinstance(ren, SceneCollector):
        ren.add_polydata_world(sph.GetOutput(), color, 1.0)
    else:
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(sph.GetOutputPort())
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(*color)
        ren.AddActor(actor)


def add_axes(ren, T, scale=0.08):
    origin = T[:3, 3]
    axis_colors = [
        (T[:3, 0], (0.92, 0.20, 0.20)),
        (T[:3, 1], (0.20, 0.82, 0.25)),
        (T[:3, 2], (0.20, 0.45, 0.95)),
    ]
    for vec, col in axis_colors:
        cyl = vtk.vtkLineSource()
        cyl.SetPoint1(*origin)
        cyl.SetPoint2(*(origin + vec * scale))
        tube = vtk.vtkTubeFilter()
        tube.SetInputConnection(cyl.GetOutputPort())
        tube.SetRadius(scale * 0.06)
        tube.SetNumberOfSides(8)
        tube.Update()
        if isinstance(ren, SceneCollector):
            ren.add_polydata_world(tube.GetOutput(), col, 1.0)
        else:
            mapper = vtk.vtkPolyDataMapper()
            mapper.SetInputConnection(tube.GetOutputPort())
            actor = vtk.vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(*col)
            ren.AddActor(actor)


def link_color(link_name):
    """Distinct link palette: left arm blue, right arm coral/orange, hands dark, torso neutral."""
    if link_name.startswith(('left_arm_', 'l_cam_flann', 'l_flann')):
        idx = int(link_name[-1]) if link_name[-1].isdigit() else 0
        return (0.20 + 0.04 * (idx % 3), 0.52 + 0.05 * (idx % 3), 0.86)
    if link_name.startswith(('right_arm_', 'r_cam_flann', 'r_flann')):
        idx = int(link_name[-1]) if link_name[-1].isdigit() else 0
        return (0.90, 0.44 + 0.05 * (idx % 3), 0.22 + 0.04 * (idx % 3))
    if 'left_hand' in link_name:
        return (0.14, 0.34, 0.62)
    if 'right_hand' in link_name:
        return (0.68, 0.28, 0.14)
    if 'wheel' in link_name:
        return (0.25, 0.26, 0.28)
    return (0.83, 0.85, 0.88)


def build(ren, q, urdf=None, show_markers=True):
    """Populate renderer with all robot links at joint pose q (radians)."""
    u = urdf or getattr(ren, 'urdf', None) or U
    if u is None:
        raise RuntimeError('Pass urdf=URDF(...) to build() or set module-level U')
    T_world = u.fk(q)
    for lname, T in T_world.items():
        if lname in u.links:
            add_link(ren, lname, T, color=link_color(lname), urdf=u)
    if show_markers:
        if 'left_hand_palm' in T_world:
            add_marker(ren, T_world['left_hand_palm'][:3, 3], color=(0.10, 0.75, 0.98), r=0.022)
        if 'right_hand_palm' in T_world:
            add_marker(ren, T_world['right_hand_palm'][:3, 3], color=(1.00, 0.55, 0.10), r=0.022)
    return T_world


def _x11_reachable():
    disp = os.environ.get('DISPLAY', '')
    if not disp or not disp.startswith(':'):
        return False
    num = disp[1:].split('.')[0]
    if not num.isdigit():
        return False
    sock_path = f'/tmp/.X11-unix/X{num}'
    for addr in (sock_path, '\0' + sock_path):
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.2)
            s.connect(addr)
            s.close()
            return True
        except Exception:
            pass
    return False


def _render_software(collector, out_png, width, height, camera, focal, fov, up, bg=(242, 244, 248)):
    """Approximate painter-algorithm triangle renderer when X11 DISPLAY is unavailable."""
    eye = np.asarray(camera, dtype=np.float64)
    target = np.asarray(focal, dtype=np.float64)
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    up_v = np.asarray(up, dtype=np.float64)
    if abs(np.dot(fwd, up_v / np.linalg.norm(up_v))) > 0.96:
        up_v = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    right = np.cross(fwd, up_v)
    right /= np.linalg.norm(right)
    true_up = np.cross(right, fwd)

    fy = 0.5 * height / math.tan(math.radians(float(fov)) * 0.5)
    fx = fy
    cx, cy = width * 0.5, height * 0.5

    light1 = np.array([0.55, 0.35, 0.75], dtype=np.float64)
    light1 /= np.linalg.norm(light1)
    light2 = np.array([-0.60, -0.40, 0.68], dtype=np.float64)
    light2 /= np.linalg.norm(light2)

    all_v0, all_v1, all_v2, all_col = [], [], [], []
    for poly, col, _opacity in collector.items:
        if poly.GetNumberOfPolys() == 0:
            continue
        pts = vtk_to_numpy(poly.GetPoints().GetData()).astype(np.float64)
        cells = vtk_to_numpy(poly.GetPolys().GetData())
        if cells.size == 0 or cells.size % 4 != 0:
            continue
        tris = cells.reshape(-1, 4)[:, 1:4]
        v0, v1, v2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
        n = np.cross(v1 - v0, v2 - v0)
        n_norm = np.linalg.norm(n, axis=1, keepdims=True)
        valid = (n_norm[:, 0] > 1e-12)
        if not np.any(valid):
            continue
        v0, v1, v2, n = v0[valid], v1[valid], v2[valid], n[valid] / n_norm[valid]
        d1 = np.abs(n @ light1)
        d2 = np.abs(n @ light2)
        shade = np.clip(0.26 + 0.58 * d1 + 0.22 * d2, 0.0, 1.0)[:, None]
        tri_rgb = np.clip(shade * (np.asarray(col, dtype=np.float64) * 255.0), 0, 255).astype(np.uint8)
        all_v0.append(v0)
        all_v1.append(v1)
        all_v2.append(v2)
        all_col.append(tri_rgb)

    canvas = np.full((height, width, 3), bg, dtype=np.uint8)
    if not all_v0:
        Image.fromarray(canvas).save(out_png)
        return

    v0 = np.vstack(all_v0)
    v1 = np.vstack(all_v1)
    v2 = np.vstack(all_v2)
    cols = np.vstack(all_col)

    def project(pts_w):
        rel = pts_w - eye
        x_cam = rel @ right
        y_cam = rel @ true_up
        z_cam = rel @ fwd
        z_safe = np.maximum(z_cam, 0.05)
        u = cx + fx * (x_cam / z_safe)
        v = cy - fy * (y_cam / z_safe)
        return u, v, z_cam

    u0, p0, z0 = project(v0)
    u1, p1, z1 = project(v1)
    u2, p2, z2 = project(v2)
    z_mean = (z0 + z1 + z2) / 3.0

    in_front = (z0 > 0.05) & (z1 > 0.05) & (z2 > 0.05)
    umin = np.minimum(np.minimum(u0, u1), u2)
    umax = np.maximum(np.maximum(u0, u1), u2)
    vmin = np.minimum(np.minimum(p0, p1), p2)
    vmax = np.maximum(np.maximum(p0, p1), p2)
    vis = in_front & (umax >= 0) & (umin < width) & (vmax >= 0) & (vmin < height)

    idx = np.where(vis)[0]
    # Painter's algorithm (back-to-front) + PIL polygon draw for clean anti-aliased edges
    order = idx[np.argsort(-z_mean[idx])]
    im = Image.fromarray(canvas)
    from PIL import ImageDraw
    draw = ImageDraw.Draw(im)
    u0_o, p0_o = u0[order], p0[order]
    u1_o, p1_o = u1[order], p1[order]
    u2_o, p2_o = u2[order], p2[order]
    col_o = cols[order]
    for i in range(len(order)):
        c = (int(col_o[i, 0]), int(col_o[i, 1]), int(col_o[i, 2]))
        draw.polygon([(float(u0_o[i]), float(p0_o[i])),
                      (float(u1_o[i]), float(p1_o[i])),
                      (float(u2_o[i]), float(p2_o[i]))], fill=c)
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    im.save(out_png)


def render(builder, out_png, camera=(2.75, 0.0, 1.45), focal=(0.02, 0.0, 1.06),
           fov=24.0, width=1280, height=720, up=None):
    """Render scene built by builder(ren) to out_png."""
    if up is None:
        eye_v = np.asarray(camera, dtype=np.float64)
        foc_v = np.asarray(focal, dtype=np.float64)
        fwd = foc_v - eye_v
        fwd /= max(1e-9, np.linalg.norm(fwd))
        up = (0.0, 1.0, 0.0) if abs(fwd[2]) > 0.95 else (0.0, 0.0, 1.0)

    if _x11_reachable():
        ren = vtk.vtkRenderer()
        ren.SetBackground(0.95, 0.96, 0.97)
        builder(ren)
        cam = ren.GetActiveCamera()
        cam.SetPosition(*camera)
        cam.SetFocalPoint(*focal)
        cam.SetViewUp(*up)
        cam.SetViewAngle(float(fov))
        ren.ResetCameraClippingRange()
        rw = vtk.vtkRenderWindow()
        rw.SetOffScreenRendering(1)
        rw.SetSize(int(width), int(height))
        rw.AddRenderer(ren)
        rw.Render()
        w2i = vtk.vtkWindowToImageFilter()
        w2i.SetInput(rw)
        w2i.Update()
        os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
        writer = vtk.vtkPNGWriter()
        writer.SetFileName(out_png)
        writer.SetInputConnection(w2i.GetOutputPort())
        writer.Write()
    else:
        coll = SceneCollector(urdf=U)
        builder(coll)
        _render_software(coll, out_png, int(width), int(height), camera, focal, float(fov), up)


# Optional module-level default URDF for interactive snippets
U = None
PKG = None
URDF_PATH = None


def _load_json_arg(spec):
    if spec is None:
        return None
    if os.path.exists(spec):
        with open(spec, encoding='utf-8') as f:
            return json.load(f)
    return json.loads(spec)


def main():
    ap = argparse.ArgumentParser(description='Fast offscreen URDF/VTK pose renderer')
    ap.add_argument('--urdf', default=URDF_PATH, help='Path to robot URDF file')
    ap.add_argument('--pkg', default=None, help='Optional package root directory for package:// meshes')
    ap.add_argument('--angles', default=None, help='JSON string/file: {"left":[7 deg], "right":[7 deg]}')
    ap.add_argument('--poses', default=None, help='Batch JSON string/file: {"pose_name": {"left":[...], "right":[...]}}')
    ap.add_argument('--pose-name', default='pose', help='Pose name prefix when using --angles')
    ap.add_argument('--out', default=os.path.join(os.getcwd(), 'urdf_out'))
    ap.add_argument('--views', nargs='+', default=['front', 'f3q', 'top', 'left_side'])
    ap.add_argument('--joint-pattern', default='{side}_arm_Joint{i}')
    ap.add_argument('--width', type=int, default=1280)
    ap.add_argument('--height', type=int, default=720)
    args = ap.parse_args()

    if not args.urdf or not os.path.exists(args.urdf):
        sys.exit(f'ERROR: URDF not found: {args.urdf}')

    urdf = URDF(args.urdf, pkg_root=args.pkg)
    poses = _load_json_arg(args.poses)
    if poses is None:
        angles = _load_json_arg(args.angles)
        if angles is None:
            sys.exit('ERROR: pass --angles JSON or --poses JSON')
        poses = {args.pose_name: angles}

    os.makedirs(args.out, exist_ok=True)
    for pname, deg_map in poses.items():
        q = q_of(deg_map, joint_pattern=args.joint_pattern)
        missing = sorted(set(q) - set(urdf.joints))
        if missing:
            sys.exit(f'ERROR: pose {pname} references joints absent from URDF: {missing}')
        T_world = urdf.fk(q)
        palm_info = {s: [round(float(x), 4) for x in T_world[f'{s}_hand_palm'][:3, 3]]
                     for s in ('left', 'right') if f'{s}_hand_palm' in T_world}
        print('URDF_FK_PALM_M', pname, json.dumps(palm_info), flush=True)
        for vname in args.views:
            if vname not in VIEWS:
                sys.exit(f'ERROR: unknown view {vname}; known={list(VIEWS)}')
            cam, foc, fov = VIEWS[vname]
            out_png = os.path.join(args.out, f'{pname}_{vname}.png')
            render(lambda ren: build(ren, q, urdf=urdf), out_png,
                   camera=cam, focal=foc, fov=fov, width=args.width, height=args.height)
            print('SAVED', out_png, flush=True)


if __name__ == '__main__':
    main()
