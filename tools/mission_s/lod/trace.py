"""Refine 2048 UV2 charts with per-texel occlusion from the original triangles."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from embreex import rtcore_scene
from embreex.mesh_construction import TriangleMesh
from PIL import Image

from bake import rasterize
from pilot import PROFILES, load


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1.e-7)


def visibility(scene, position, normals, count, mission):
    # Use the original local-space radii and distance falloff of each export.
    bias, radius, strength, floor = ((0.00065, 0.112, 0.59, 0.45) if mission
                                     else (0.002, 0.194, 0.66, 0.39))
    n = unit(normals)
    t = np.zeros_like(n)
    t[np.arange(len(n)), np.argmin(abs(n), axis=1)] = 1
    t = unit(np.cross(n, t))
    b = np.cross(n, t)
    origins = np.ascontiguousarray(position + bias * n, dtype='f')
    occ = np.zeros(len(n), dtype='f')
    for i in range(count):
        # Deterministic cosine-weighted directions on the outward hemisphere.
        r = ((i + .5) / count) ** .5
        angle = i * 2.3999632297
        direction = (t * np.float32(r*np.cos(angle)) + b * np.float32(r*np.sin(angle))
                     + n * np.float32((1-r*r)**.5))
        hits = scene.run(origins, np.ascontiguousarray(direction, dtype='f'),
                         query='DISTANCE', dists=np.full(len(n), radius, 'f'))
        occ += np.square(np.clip(1 - hits / radius, 0., 1.))
    return np.maximum(floor, 1 - strength * occ / count)


def groups(names):
    # Body panels are authored in the closed pose. Wheel coordinates are local
    # to the axle. Do not cast rays between superimposed wheels or brake pairs.
    remaining = set(names)
    for wheel in ['FL', 'FR', 'RL', 'RR', 'Wheel', 'Brake_F', 'Brake_R']:
        if wheel in remaining:
            group = {wheel, 'Brake' + wheel} & remaining
            remaining -= group
            yield sorted(group)
    yield sorted(remaining)


def chart_samples(atlas, record, v, size, cutoff):
    for part in record['chunks']:
        with np.load(atlas / part['file'], allow_pickle=False) as saved:
            uv, indices = saved['uv2'], saved['indices']
            faces = saved['source_vertex'][indices]
            start = part['first_triangle']
            if not np.array_equal(v[8][start:start+len(indices)], faces):
                raise ValueError('Source index sequence mismatch')
            # Never overwrite AO lookup rows, mixed-material fallback or padding.
            direct = np.all((uv[indices, 1] < cutoff / size), axis=1)
            direct &= np.any(uv[indices] != 0, axis=(1, 2))
            reference = faces[direct]
            for xy, face, bary in rasterize(uv, indices[direct], size):
                tri = reference[face]
                p, n = [np.einsum('ij,ijk->ik', bary, v[k][tri]) for k in (0, 1)]
                yield xy, p, n


def trace(src, atlas, out, rays):
    stats = json.loads((atlas / 'stats.json').read_text())
    model = stats['model']
    slug, prefix, expected = PROFILES[model]
    uv = stats['uv2']
    size, reserved = uv['width'], uv['reserved_rows']
    if size != 2048 or not reserved or uv['height'] != size:
        raise ValueError('Expected a 2048 UV2 bake with reserved lookup rows')
    if not 1 <= rays <= 256 or out.exists() or any(
        out.resolve().is_relative_to(p.resolve()) for p in (src, atlas)
    ):
        raise ValueError('Use 1-256 rays and a new output directory outside both inputs')
    cutoff = size - reserved
    meshes = {}
    for name in expected:
        path = src / 'Ego' / slug / 'Meshes' / (prefix + name + '.mesh')
        if hashlib.sha256(path.read_bytes()).hexdigest() != stats['source_sha256'][path.relative_to(src).as_posix()]:
            raise ValueError('Geometry does not match the UV2 sidecars')
        meshes[name], = load(path)
    with Image.open(atlas / 'AOMetalRough.png') as image:
        pixels = np.array(image)
    if pixels.shape != (size, size, 4) or pixels.dtype != np.uint8:
        raise ValueError('Expected a 2048 RGBA8 texture')
    alpha = pixels[:, :, 3].copy()
    used = np.zeros((size, size), bool)
    report = {'model': model, 'rays_per_texel': rays, 'traced_by_mesh': {}}
    for group in groups(meshes):
        scene = rtcore_scene.EmbreeScene()
        triangles = [TriangleMesh(scene, meshes[key][0][meshes[key][8]]) for key in group]
        for name in group:
            samples = list(chart_samples(atlas, uv['meshes'][name], meshes[name], size, cutoff))
            count = 0
            if samples:
                xy, points, normals = [np.concatenate(a) for a in zip(*samples)]
                x, y = xy.T
                ok = (y < cutoff) & (pixels[y, x, 2] == 255) & ~used[y, x]
                ok &= np.linalg.norm(normals, axis=1) > .5
                x, y, points, normals = x[ok], y[ok], points[ok], normals[ok]
                for start in range(0, len(x), 65536):
                    idx = slice(start, start+65536)
                    field = visibility(scene, points[idx], normals[idx], rays, model == 'missionshq4')
                    yx = (y[idx], x[idx])
                    # Preserve the original baked lighting while adding contact detail.
                    alpha[yx] = np.rint(.5 * pixels[yx][..., 3] + .5 * field * 255).astype('u1')
                    used[yx] = True
                count = len(x)
            report['traced_by_mesh'][name] = count
            print(model, name, count, flush=True)
        del triangles, scene
    delta = abs(alpha.astype('i') - pixels[:, :, 3])
    report.update(traced_texels=int(used.sum()), changed_texels=int((delta != 0).sum()),
                  mean_abs_delta_8bit=float(delta[used].mean()) if used.any() else 0,
                  max_abs_delta_8bit=int(delta.max()))
    if not delta.any() or delta[cutoff:].any() or delta[~used].any():
        raise RuntimeError('Missing AO detail or unexpected change outside traced charts')
    pixels[:, :, 3] = alpha
    out.mkdir(parents=True)
    dest = out / 'AOMetalRough.png'
    Image.fromarray(pixels).save(dest)
    with Image.open(dest) as result:
        if not np.array_equal(pixels, np.asarray(result)):
            raise RuntimeError('Material atlas readback failed')
    (out / 'trace.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('source', 'uv2', 'out'):
        parser.add_argument('--'+flag, type=Path, required=True)
    parser.add_argument('--rays', type=int, default=24)
    args = parser.parse_args()
    trace(args.source, args.uv2, args.out, args.rays)
