"""Bake high-density HQ5 vertex AO and material fields to a second UV chart.

A geometric projection resamples the high-density source in each UV footprint.
No new lighting, geometry or ambient occlusion is synthesized. Keep the original
vertex fields as fallback for charts too small to resolve uniquely at 1024 px.
"""

import re
import struct
from io import BytesIO

import numpy as np
import xatlas
from PIL import Image
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

SZ = 1024


def rasterize(uv, f):
    """Yield normalized barycentrics at texel centers for each triangle interior."""
    corners = uv[f] * SZ - 0.5
    for start in range(0, len(f), 512):
        tri = corners[start : start + 512]
        lo = np.maximum(0, np.ceil(tri.min(axis=1)).astype("i"))
        hi = np.minimum(SZ - 1, np.floor(tri.max(axis=1)).astype("i"))
        size = np.maximum(0, hi - lo + 1)
        count = size.prod(axis=1)
        row = np.repeat(np.arange(len(tri)), count)
        off = np.arange(len(row)) - np.repeat(np.cumsum(count) - count, count)
        xy = lo[row] + np.column_stack([off % size[row, 0], off // size[row, 0]])
        a, b, c = np.moveaxis(tri, 1, 0)
        d = xy - a[row]

        def cross(x, y):
            return x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]

        denom = cross(b - a, c - a)[row]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = cross(d, (c - a)[row]) / denom
            v = cross((b - a)[row], d) / denom
        w = np.column_stack([1 - u - v, u, v])
        ok = np.all(w >= -1.0e-5, axis=1) & (abs(denom) > 1.0e-7)
        if np.any(ok):
            yield xy[ok], row[ok] + start, w[ok].astype("f")


def metrics(v):
    # Avoid crossing thin shells and material seams during projection.
    return np.column_stack([v[0], v[1] * 0.022, v[3][:, :3] * 0.10, v[4] * 0.22]).astype("f")


def interpolator(v):
    feature = metrics(v)
    f = v[8]
    vertices = f.ravel()
    order = np.argsort(vertices, kind="stable")
    counts = np.bincount(vertices, minlength=len(feature))
    used = np.flatnonzero(counts)
    tree = cKDTree(feature[used])
    begins = np.cumsum(counts) - counts
    values = np.column_stack([v[3][:, 3], v[4]])

    def project(q):
        # Use the closest attribute-compatible vertex, then test all incident faces.
        _, near = tree.query(q, workers=2)
        near = used[near]
        k = counts[near]
        if not np.all(k):
            raise ValueError("Unreferenced HQ5 source vertex")
        start = np.cumsum(k) - k
        ids = np.repeat(np.arange(len(near)), k)
        row = begins[near][ids] + np.arange(len(ids)) - start[ids]
        face = f[order[row] // 3]
        a, b, c = np.moveaxis(feature[face], 1, 0)
        e1 = b - a
        e2 = c - a
        d = q[ids] - a

        def dot(a, b):
            return np.einsum("ij,ij->i", a, b)

        g, h, i = dot(e1, e1), dot(e1, e2), dot(e2, e2)
        j, l = dot(d, e1), dot(d, e2)
        det = g * i - h * h
        det = np.where(det > 1.0e-22, det, np.inf)
        u = (i * j - h * l) / det
        w = (g * l - h * j) / det
        weights = np.maximum(np.column_stack([1 - u - w, u, w]), 0)
        weights /= weights.sum(axis=1, keepdims=True)
        rem = d - e1 * weights[:, 1, None] - e2 * weights[:, 2, None]
        errors = dot(rem, rem)
        best = np.minimum.reduceat(errors, start)
        winners = np.flatnonzero(errors == best[ids])
        first = winners[np.r_[True, np.diff(ids[winners]) != 0]]
        val = np.einsum("ij,ijk->ik", weights[first], values[face[first]])
        return val, best

    return project


def stream_texture(data, path, png):
    raw = BytesIO()
    Image.fromarray(data).save(raw, format="PNG", compress_level=7)
    png.write_bytes(raw.getvalue())
    packed = b"PNG " + raw.getvalue()
    # StreamTexture v3: linear data, no repeat or sRGB conversion, one lossless level.
    path.write_bytes(struct.pack("<4s6I", b"GDST", SZ, SZ, 4, 1 << 20, 1, len(packed)) + packed)


def bind(folder):
    shader = folder / "MS_Body.shader"
    material = folder / "MS_Body.tres"
    s = shader.read_text()
    key = "    float metal=clamp(UV.x,0.0,1.0);\n    float rough=clamp(UV.y,0.08,0.72);\n    float ao=COLOR.a;"
    if s.count(key) != 1 or s.count("uniform sampler2D twill;") != 1:
        raise ValueError("Unexpected HQ5 body shader")
    s = s.replace(
        "uniform sampler2D twill;", "uniform sampler2D twill;\nuniform sampler2D ao_metal_rough;"
    )
    s = s.replace(
        key,
        """    // BC3 alpha stores AO. Fall back to vertex data near thin chart edges
    // and on small parts where filtered material tags lose precision.
    vec4 amr=texture(ao_metal_rough,UV2,-0.75);
    float valid=step(0.92,amr.b)*(1.0-step(0.025,abs(amr.r-UV.x)))*(1.0-step(0.025,abs(amr.g-UV.y)));
    float metal=clamp(mix(UV.x,amr.r,valid*0.125),0.0,1.0);
    float rough=clamp(mix(UV.y,amr.g,valid),0.08,0.72);
    float ao=mix(COLOR.a,amr.a,valid);""",
    )
    s = s.replace("abs(metal-", "abs(UV.x-")
    base = material.read_text()
    ids = re.findall(r"^\[ext_resource [^\n]*\bid=(\d+)\]", base, re.MULTILINE)
    if (
        not ids
        or base.count("[resource]") != 1
        or base.count("load_steps=") != 1
        or "ao_metal_rough" in base
    ):
        raise ValueError("Unexpected HQ5 body material")
    rid = 1 + max(map(int, ids))
    text = re.sub(r"load_steps=(\d+)", lambda m: "load_steps=" + str(1 + int(m[1])), base)
    text = text.replace(
        "[resource]",
        f'[ext_resource path="res://Ego/MissionS/HQ/AOMetalRough.stex" type="StreamTexture" id={rid}]\n\n[resource]',
    )
    material.write_text(text.rstrip() + f"\nshader_param/ao_metal_rough = ExtResource( {rid} )\n")
    shader.write_text(s)


def build(folder, original, reduced, png):
    atlas = xatlas.Atlas()
    for name in original:
        v = reduced[name]
        atlas.add_mesh(v[0], v[8], v[1])
    opts = xatlas.PackOptions()
    opts.resolution = SZ
    opts.padding = 3
    atlas.generate(pack_options=opts)
    if atlas.atlas_count != 1:
        raise ValueError("Atlas overflow")
    image = np.zeros((SZ, SZ, 4), "f")
    report = {"charts": atlas.chart_count, "width": SZ, "height": SZ, "parts": {}}
    for i, name in enumerate(original):
        v = reduced[name]
        remap, faces, uv = atlas[i]
        if not np.isfinite(uv).all() or uv.min() < 0 or uv.max() > 1:
            raise ValueError("Invalid UV2 coordinates")
        if not np.array_equal(remap[faces], v[8]):
            raise ValueError("xatlas changed topology")
        w = {key: t[remap] for key, t in v.items() if key != 8}
        w[5] = uv
        w[8] = faces
        reduced[name] = w
        interpolate = interpolator(original[name])
        feature = metrics(w)
        hits = 0
        near_count = 0
        for xy, i_face, bary in rasterize(uv, faces):
            ids = faces[i_face]
            q = np.einsum("ij,ijk->ik", bary, feature[ids])
            val, error = interpolate(q)
            x, y = xy.T
            image[y, x, :3] = val
            image[y, x, 3] = error < 0.006**2
            hits += len(x)
            near_count += int((error < 0.006**2).sum())
        report["parts"][name] = {"samples": hits, "valid_projection": near_count}
        print("Baked", name, hits, near_count, flush=True)
    mask = image[:, :, 3] > 0.5
    report["valid_texels"] = int(mask.sum())
    if not mask.any():
        raise ValueError("No valid source projection for UV2 atlas")
    dist, indices = distance_transform_edt(~mask, return_indices=True)
    extended = image[tuple(indices)]
    extended[dist > 1.5, 3] = 0
    # Disallow sampling the origin, reserved by xatlas for unmappable faces.
    extended[:2, :2, 3] = 0
    out = folder / "HQ/AOMetalRough.stex"
    # BC3 retains AO on its independent alpha plane.
    pixels = np.clip(np.rint(255 * extended[:, :, [1, 2, 3, 0]]), 0, 255).astype("u1")
    stream_texture(pixels, out, png)
    bind(folder)
    report["stex_bytes"] = out.stat().st_size
    return report
