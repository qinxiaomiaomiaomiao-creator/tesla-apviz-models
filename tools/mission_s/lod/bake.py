"""Create offline UV2 sidecars and a material atlas for unmodified vehicle triangles."""

import numpy as np
import xatlas
from PIL import Image
from scipy.ndimage import distance_transform_edt

MAX_VERTICES = 65535


def rasterize(uv, f, size_px):
    """Yield normalized barycentrics at texel centers for each triangle interior."""
    corners = uv[f] * size_px - 0.5
    for start in range(0, len(f), 512):
        tri = corners[start : start + 512]
        lo = np.maximum(0, np.ceil(tri.min(axis=1)).astype("i"))
        hi = np.minimum(size_px - 1, np.floor(tri.max(axis=1)).astype("i"))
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


def chunks(faces, first=0):
    """Split only the UV2 representation, always on full triangle boundaries."""
    used, local = np.unique(faces, return_inverse=True)
    if len(used) <= MAX_VERTICES:
        yield first, used, local.reshape(-1, 3).astype("<u2")
        return
    mid = len(faces) // 2
    yield from chunks(faces[:mid], first)
    yield from chunks(faces[mid:], first + mid)


def save_chunks(out, name, remap, faces, uv, source_faces):
    if not np.array_equal(remap[faces], source_faces):
        raise ValueError("UV unwrap changed triangle order or winding in " + name)
    parts = []
    for i, (first, used, indices) in enumerate(chunks(faces)):
        path = out / f"{name}.{i}.npz"
        np.savez_compressed(
            path,
            indices=indices,
            uv2=uv[used].astype("<f4"),
            source_vertex=remap[used].astype("<u2"),
        )
        with np.load(path, allow_pickle=False) as saved:
            idx = saved["indices"]
            vertex = saved["source_vertex"]
            if not (len(vertex) <= MAX_VERTICES and idx.max() < len(vertex)):
                raise ValueError("UV2 chunk exceeds 16-bit bounds")
            if not np.array_equal(vertex[idx], source_faces[first : first + len(idx)]):
                raise ValueError("UV2 source remap mismatch")
            if not np.array_equal(saved["uv2"][idx], uv[faces[first : first + len(idx)]]):
                raise ValueError("UV2 coordinates changed during serialization")
        parts.append(
            {
                "file": path.name,
                "first_triangle": first,
                "triangles": len(indices),
                "vertices": len(used),
            }
        )
    if sum(item["triangles"] for item in parts) != len(source_faces):
        raise ValueError("Missing triangles after UV2 partitioning")
    return parts


def bilinear(pixels, coords):
    """Linear base-level sampling with clamp-to-edge, without color conversion."""
    size = len(pixels)
    p = np.clip(coords * size - 0.5, 0, size - 1)
    x, y = np.floor(p).astype("i").T
    dx, dy = (p - np.floor(p)).T[:, :, None]
    x1 = np.minimum(x + 1, size - 1)
    y1 = np.minimum(y + 1, size - 1)
    return (
        (pixels[y, x] * (1 - dx) + pixels[y, x1] * dx) * (1 - dy)
        + (pixels[y1, x] * (1 - dx) + pixels[y1, x1] * dx) * dy
    ) / 255.0


def test_samples(pixels, uv, face_uv, v):
    # Probe vertices, edge midpoints and centroids. These finite samples do not
    # prove that every interior point or a compressed mip chain is accurate.
    corners = uv[face_uv]
    expected = np.column_stack([v[4], v[3][:, 3]])[v[8]]
    errors = np.zeros((len(corners), 3), "f")
    valid = np.ones(len(corners), bool)
    for weights in (
        (1, 0, 0),
        (0, 1, 0),
        (0, 0, 1),
        (0.5, 0.5, 0),
        (0.5, 0, 0.5),
        (0, 0.5, 0.5),
        (1 / 3, 1 / 3, 1 / 3),
    ):
        weights = np.asarray(weights, "f")
        coords = np.einsum("ijk,j->ik", corners, weights)
        sample = bilinear(pixels, coords)
        ref = np.einsum("ijk,j->ik", expected, weights)
        errors = np.maximum(errors, abs(sample[:, [0, 1, 3]] - ref))
        valid &= sample[:, 2] > 0.92
    valid &= (errors[:, 0] < 0.004) & (errors[:, 1] < 0.004) & (errors[:, 2] < 0.02)
    return valid, errors


def reserve_ramps(pixels, tags):
    """For unresolved constant-material facets, encode AO as a one-dimensional lookup."""
    slots = len(pixels) // 256
    for i, tag in enumerate(tags):
        y = len(pixels) - 4 * (i // slots + 1)
        x = (i % slots) * 256
        pixels[y : y + 4, x : x + 256, :2] = np.rint(tag * 255).astype("u1")
        pixels[y : y + 4, x : x + 256, 2] = 255
        pixels[y : y + 4, x : x + 256, 3] = np.arange(256, dtype="u1")


def supplement(v, remap, faces, uv, missing, tags, size):
    """Use one row per metallic/roughness pair. Do not merge source vertices."""
    rows = {tuple(x): i for i, x in enumerate(tags)}
    varying = np.any(np.ptp(v[4][v[8]], axis=1) > 1.0e-6, axis=1)
    use = missing & ~varying
    selected, local = np.unique(v[8][use], return_inverse=True)
    tag = np.array([rows[tuple(x)] for x in v[4][selected]], dtype="i")
    x = (tag % (size // 256)) * 256 + v[3][selected, 3] * 255 + 0.5
    y = size - 4 * (tag // (size // 256) + 1) + 1.5
    extra = np.column_stack([x, y]).astype("f") / size
    faces = faces.copy()
    faces[use] = local.reshape(-1, 3) + len(uv)
    remap = np.concatenate([remap, selected])
    uv = np.vstack([uv, extra])
    # If a mixed-material triangle lacks a reliable chart leave it in vertex mode.
    fallback = missing & varying
    if np.any(fallback):
        ids = v[8][fallback].ravel()
        faces[fallback] = np.arange(len(ids)).reshape(-1, 3) + len(uv)
        uv = np.vstack([uv, np.zeros((len(ids), 2), "f")])
        remap = np.concatenate([remap, ids])
    used, indices = np.unique(faces, return_inverse=True)
    return remap[used], indices.reshape(-1, 3).astype("I"), uv[used], int(use.sum())


def build(original, out, size=1024, prefix="MS_"):
    atlas = xatlas.Atlas()
    for v in original.values():
        atlas.add_mesh(v[0], v[8], v[1])
    opts = xatlas.PackOptions()
    opts.resolution = size
    opts.padding = 3
    atlas.generate(pack_options=opts)
    if atlas.atlas_count != 1:
        raise ValueError("Atlas overflow")
    tags = np.unique(np.vstack([v[4] for v in original.values()]), axis=0)
    reserved = 4 * ((len(tags) + size // 256 - 1) // (size // 256)) + 4 if size == 2048 else 0
    if reserved >= size:
        raise ValueError("Too many unique material tags")
    report = {
        "width": size,
        "height": size,
        "charts": atlas.chart_count,
        "reserved_rows": reserved,
        "meshes": {},
    }
    rgba = np.zeros((size, size, 4), "f")
    geometry = {}
    for i, (name, v) in enumerate(original.items()):
        remap, faces, uv = atlas[i]
        if not np.isfinite(uv).all() or uv.min() < 0 or uv.max() > 1:
            raise ValueError("Invalid atlas coordinates")
        if not np.array_equal(remap[faces], v[8]):
            raise ValueError("Source topology mismatch")
        uv[:, 1] *= (size - reserved) / size
        fields = np.column_stack([v[4], np.ones(len(v[0]), "f"), v[3][:, 3]])
        covered = np.zeros(len(faces), bool)
        for xy, face, bary in rasterize(uv, faces, size):
            x, y = xy.T
            rgba[y, x] = np.einsum("ij,ijk->ik", bary, fields[v[8][face]])
            covered[face] = True
        xyz = v[0][v[8]]
        area = np.linalg.norm(np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0]), axis=1) * 0.5
        report["meshes"][name] = {
            "area": float(area.sum()),
            "area_without_texel_center": float(area[~covered].sum()),
            "original_vertices": len(v[0]),
            "unwrapped_vertices": len(remap),
            "triangles": len(faces),
            "triangles_without_texel_center": int((~covered).sum()),
        }
        geometry[name] = (remap, faces, uv, covered)
    mask = rgba[:, :, 2] > 0.5
    if not mask.any():
        raise ValueError("No valid UV2 samples")
    report["valid_texels_before_padding"] = int(mask.sum())
    distance, nearest = distance_transform_edt(~mask, return_indices=True)
    extended = rgba[tuple(nearest)]
    extended[distance > 1.5, 2] = 0
    extended[:2, :2, 2] = 0
    pixels = np.clip(np.rint(255 * extended), 0, 255).astype("u1")
    del distance, nearest, extended, rgba
    if reserved:
        reserve_ramps(pixels, tags)
    path = out / "AOMetalRough.png"
    Image.fromarray(pixels).save(path, compress_level=7)
    with Image.open(path) as texture:
        actual = np.asarray(texture)
        if texture.size != (size, size) or not np.array_equal(actual, pixels):
            raise ValueError("Unexpected material texture readback")
    for name, v in original.items():
        remap, faces, uv, covered = geometry[name]
        direct, errors = test_samples(actual, uv, faces, v)
        direct &= covered
        ramp = 0
        if reserved:
            remap, faces, uv, ramp = supplement(v, remap, faces, uv, ~direct, tags, size)
        parts = save_chunks(out, prefix + name, remap, faces, uv, v[8])
        ok, errors = test_samples(actual, uv, faces, v)
        if not reserved:
            ok &= covered
        report["meshes"][name].update(
            {
                "uv2_vertices": len(remap),
                "chunks": parts,
                "direct_pass": int(direct.sum()),
                "ramp_triangles": ramp,
                "samples_per_triangle": 7,
                "sampled_pass": int(ok.sum()),
                "sampled_failure": int((~ok).sum()),
                "max_error_metal_rough_ao_passed": errors[ok].max(axis=0).tolist()
                if ok.any()
                else [],
            }
        )
        print(
            name,
            len(faces),
            "triangles,",
            int(direct.sum()),
            "direct,",
            ramp,
            "AO ramp,",
            int((~ok).sum()),
            "unresolved,",
            len(parts),
            "chunks",
            flush=True,
        )
    return report
