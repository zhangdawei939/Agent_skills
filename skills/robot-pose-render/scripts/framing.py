"""Bounding-sphere camera fit, independent of USD and rendering libraries."""
import math


def fit_camera(low, high, direction, aspect, vertical_fov_deg, up_axis='Z', margin=1.2):
    vals = tuple(low) + tuple(high) + tuple(direction) + (aspect, vertical_fov_deg, margin)
    if not all(math.isfinite(float(x)) for x in vals):
        raise ValueError('Bounds and camera parameters must be finite')
    if any(high[i] < low[i] for i in range(3)) or aspect <= 0 or not 0 < vertical_fov_deg < 180 or margin <= 1:
        raise ValueError('Invalid bounds or camera parameters')
    center = tuple((low[i] + high[i]) / 2 for i in range(3))
    radius = math.sqrt(sum((high[i] - low[i]) ** 2 for i in range(3))) / 2
    norm = math.sqrt(sum(x*x for x in direction))
    if radius <= 0 or norm <= 0 or up_axis not in ('Y', 'Z'):
        raise ValueError('Asset must have nonzero bounds and a valid camera direction')
    d = tuple(x / norm for x in direction)
    half_v = math.radians(vertical_fov_deg) / 2
    half_h = math.atan(math.tan(half_v) * aspect)
    dist = margin * radius / math.sin(min(half_v, half_h))
    eye = tuple(center[i] + d[i] * dist for i in range(3))
    up = (0, 1, 0) if up_axis == 'Y' else (0, 0, 1)
    if abs(sum(d[i] * up[i] for i in range(3))) > 0.95:
        up = (0, 0, 1) if up_axis == 'Y' else (0, 1, 0)
    return eye, center, up, max(dist - radius * 1.1, radius * 0.001), dist + radius * 1.1
