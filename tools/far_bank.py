"""Project the actual background buildings into the native water mask and depth grid."""
from functools import lru_cache
from pathlib import Path
import json
import os
import shutil
import tempfile

import numpy as np
from PIL import Image

NEAR = 0.3


def visible_triangles(camera_points, triangles):
    """Clip any triangle crossing the camera plane before perspective division."""
    near = 1e-4
    for face in triangles:
        tri = camera_points[face]
        if np.all(tri[:, 2] >= near):
            yield tri
            continue
        if np.all(tri[:, 2] < near):
            continue
        polygon = []
        previous = tri[-1]
        for point in tri:
            if (point[2] >= near) != (previous[2] >= near):
                fraction = (near - previous[2]) / (point[2] - previous[2])
                polygon.append(previous + fraction * (point - previous))
            if point[2] >= near:
                polygon.append(point)
            previous = point
        for i in range(1, len(polygon) - 1):
            yield np.array([polygon[0], polygon[i], polygon[i + 1]])


def project(record, size, vertices, triangles, reflected=False):
    width, height = size
    eye = np.array(record['pos'], dtype=float)
    forward = np.array(record['tgt']) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    if reflected:
        vertices = vertices * [1, -1, 1]
    relative = vertices - eye
    camera_points = np.column_stack((relative @ right, relative @ up, relative @ forward))
    tx = record['tan'] * record['aspect']
    ty = record['tan']
    # Rays are sampled on the grid endpoints, exactly as in Blender aux().
    ray_x = np.linspace(-tx, tx, width)
    ray_y = np.linspace(ty, -ty, height)
    nearest = np.full((height, width), np.inf, dtype=np.float32)
    for triangle in visible_triangles(camera_points, triangles):
        z = triangle[:, 2]
        xy = np.column_stack(((0.5 + triangle[:, 0] / (2 * tx * z)) * (width - 1),
                              (0.5 - triangle[:, 1] / (2 * ty * z)) * (height - 1)))
        a, b, c = xy
        low = np.maximum(0, np.ceil(xy.min(axis=0)).astype(int))
        high = np.minimum([width - 1, height - 1], np.floor(xy.max(axis=0)).astype(int))
        if np.any(low > high):
            continue
        ab, ac = b - a, c - a
        det = ab[0] * ac[1] - ab[1] * ac[0]
        if abs(det) < 1e-10:
            continue
        x0, y0 = low
        x1, y1 = high + 1
        x = np.arange(x0, x1) - a[0]
        y = np.arange(y0, y1)[:, None] - a[1]
        u = (x * ac[1] - y * ac[0]) / det
        v = (ab[0] * y - ab[1] * x) / det
        inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        # Perspective-correct interpolation of the intersection, before normalising the ray.
        inv_z = (1 - u - v) / z[0] + u / z[1] + v / z[2]
        with np.errstate(divide='ignore', invalid='ignore'):
            depth = 1 / inv_z
        dy = forward[1] + up[1] * ray_y[y0:y1, None]
        point_y = eye[1] + dy * depth
        inside &= (point_y <= 0 if reflected else point_y >= 0)
        norm = np.sqrt(1 + ray_x[x0:x1]**2 + ray_y[y0:y1, None]**2)
        current = nearest[y0:y1,x0:x1]
        np.minimum(current, depth * norm, out=current, where=inside)
    return nearest


@lru_cache(maxsize=1)
def geometry():
    data = json.loads(Path(__file__).with_name('far-bank-geometry.json').read_bytes())
    return data['sceneRevisions'], np.asarray(data['vertices']), np.asarray(data['triangles'])


def corrected_mask(record, image, vertices, triangles):
    mask = np.array(image.convert('L'))
    direct = project(record, image.size, vertices, triangles)
    mask[np.isfinite(direct)] = 0
    return Image.fromarray(mask)


def corrected_grid(record, image, vertices, triangles):
    grid = np.array(image.convert('RGB'))
    old_code = (grid[:, :, 0].astype(np.uint16) << 8) | grid[:, :, 1]
    old_distance = NEAR * 65535 / np.maximum(1, old_code)
    direct = project(record, image.size, vertices, triangles)
    reflected = project(record, image.size, vertices, triangles, reflected=True)
    on_water = grid[:, :, 2] >= 128
    covered = on_water & np.isfinite(direct)
    grid[:, :, 2][covered] = 0
    candidate = np.where(on_water & ~covered, reflected, direct)
    closer = candidate < old_distance
    # Preserve the original integer codes outside the surveyed buildings.
    code = np.rint(NEAR * 65535 / np.maximum(NEAR, candidate[closer])).clip(0, 65535).astype(np.uint16)
    grid[:, :, 0][closer] = code >> 8
    grid[:, :, 1][closer] = code & 255
    return Image.fromarray(grid)


def link_or_copy(original, destination):
    try:
        return os.link(original, destination)
    except OSError:
        return shutil.copy2(original, destination)


def install_far_bank(target, record, prefix):
    """Install corrected auxiliary maps without invalidating old photo or light URLs."""
    if not record.get('bundle') or record.get('farBankDepth') == 1:
        return record
    revisions, vertices, triangles = geometry()
    if record.get('sceneRevision') not in revisions:
        return record
    original = target / record['bundle']
    destination = original.with_name(original.name + '-bank1')
    if not destination.exists():
        with tempfile.TemporaryDirectory(dir=original.parent) as scratch:
            copy = Path(scratch) / 'camera'
            shutil.copytree(original, copy, copy_function=link_or_copy)
            mask_name = prefix + '-m.png'
            inputs = [(Path(mask_name), corrected_mask), (Path(prefix + '-d.png'), corrected_grid)]
            if (original / 'full' / mask_name).exists():
                inputs.append((Path('full') / mask_name, corrected_mask))
            for relative, correct in inputs:
                with Image.open(original / relative) as source:
                    output = correct(record, source, vertices, triangles)
                # Some copies are hard links to the sealed photograph. Replace
                # the temporary directory entry before writing any changed bytes.
                (copy / relative).unlink()
                output.save(copy / relative, optimize=True)
            try:
                copy.rename(destination)
            except OSError:
                if not destination.is_dir():
                    raise
    bundle = destination.relative_to(target).as_posix()
    revised = dict(record, bundle=bundle, farBankDepth=1)
    if record.get('lightPreview'):
        revised['lightPreview'] = bundle + '/' + Path(record['lightPreview']).name
    return revised
