"""Inspect full-resolution vehicle meshes. Optional UV2 data is written separately."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
import zstandard as zstd

# Triangle counts of the full-resolution, single-surface opaque meshes.
# Reject reduced inputs before creating an atlas.
OPAQUE = {
    "Body": 107060,
    "Body2": 106928,
    "Body3": 25169,
    "Brake_F": 1590,
    "Brake_R": 1590,
    "DoorL": 13878,
    "DoorR": 13878,
    "Hood": 23720,
    "MirrorL": 1272,
    "MirrorR": 1272,
    "Trunk": 12098,
    "Wheel": 18164,
}


# Each profile uses its original mesh names, including separate front/rear
# and left/right tires. Only parts shaded by the opaque body material receive UV2.
def four_corner(body, doors, hood, trunk, mirror, brake, front, rear, rear_doors=None):
    counts = {
        "Body": body[0],
        "Body2": body[1],
        "Body3": body[2],
        "DoorL": doors,
        "DoorR": doors,
        "Hood": hood,
        "Trunk": trunk,
        "MirrorL": mirror,
        "MirrorR": mirror,
        "FL": front,
        "FR": front,
        "RL": rear,
        "RR": rear,
    }
    counts.update({"Brake" + code: brake for code in ("FL", "FR", "RL", "RR")})
    if rear_doors:
        counts.update({"RearDoorL": rear_doors, "RearDoorR": rear_doors})
    return counts


FXX = four_corner((59698, 31563, 47432), 11325, 8412, 11252, 1072, 1206, 17631, 17631)
PROFILES = {
    "missionshq4": ("MissionS", "MS_", OPAQUE),
    "g63": (
        "AMGG63",
        "",
        four_corner((54844, 45214, 35428), 6188, 2466, 9682, 1488, 1182, 24060, 24060, 4952),
    ),
    "huayra": (
        "Huayra",
        "",
        four_corner((74156, 65206, 44782), 17798, 1576, 876, 2108, 656, 19346, 19364),
    ),
    "fxxkevo": ("FXXKEvo", "", FXX),
    "fxxkice": ("FXXKIce", "", {**FXX, "Body": 60378, "Body3": 47624}),
}


def load(path):
    """Restricted RSCC decoder. Reads only the tested v3 stream layout."""
    if path.stat().st_size > 16_000_000:
        raise ValueError("Unexpected mesh size")
    b = path.read_bytes()
    kind, block, n = struct.unpack_from("<3I", b, 4)
    if not (b[:4] == b[-4:] == b"RSCC" and kind == 2 and block == 4096 and 0 < n < 16_000_000):
        raise ValueError("Not a supported mesh: " + str(path))
    count = n // block + 1
    lengths = struct.unpack_from(f"<{count}I", b, 16)
    cursor = 16 + 4 * count
    data = bytearray()
    for block_index, size in enumerate(lengths):
        if size > 2 * block:
            raise ValueError("Unexpected compressed size")
        frame = b[cursor : cursor + size]
        advertised = zstd.frame_content_size(frame)
        if advertised > block:
            raise ValueError("Unexpected frame size")
        part = zstd.ZstdDecompressor().decompress(frame, block)
        if len(part) != min(block, n - block_index * block):
            raise ValueError("Unexpected block size")
        data.extend(part)
        cursor += size
    if len(data) != n or cursor + 4 != len(b):
        raise ValueError("Truncated RSCC")

    def u(pos):
        return struct.unpack_from("<I", data, pos)[0]

    start = 0
    while (start := data.find(b"array_data\0", start)) >= 0:
        pos = start + 19
        length = u(pos - 4)
        nv = u(data.index(b"vertex_count\0", pos + length) + 17)
        ix = data.index(b"array_index_data\0", pos + length) + 25
        ni = u(data.index(b"index_count\0", ix + u(ix - 4)) + 16)
        if not (
            0 < nv <= 65535 and ni > 0 and ni % 3 == 0 and u(ix - 4) == 2 * ni and length % nv == 0
        ):
            raise ValueError("Invalid 16-bit mesh")
        stride = length // nv
        if stride not in (16, 20, 24):
            raise ValueError("Unsupported input vertex layout")

        def view(t, cols, off, nv=nv, pos=pos, stride=stride):
            return np.ndarray(
                (nv, cols), t, buffer=data, offset=pos + off, strides=(stride, np.dtype(t).itemsize)
            ).astype("f")

        # Godot 3 Mesh.ArrayType slots: position=0, normal=1, color=3, UV=4, UV2=5, index=8.
        attrs = {
            0: view("<f4", 3, 0),
            1: view("i1", 3, 12) / 127.0,
            8: np.frombuffer(data, "<u2", ni, ix).astype("I").reshape(-1, 3),
        }
        if stride >= 20:
            attrs[3] = view("u1", 4, 16) / 255.0
        if stride == 24:
            attrs[4] = view("<f2", 2, 20)
        if attrs[8].max() >= nv or not all(np.isfinite(t).all() for t in attrs.values()):
            raise ValueError("Invalid indices or nonfinite attributes")
        yield attrs
        start = ix + 2 * ni


def shape_stats(v):
    f = v[8]
    p = v[0][f]
    cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    area = np.linalg.norm(cross, axis=1)
    wrong = np.sum(cross * v[1][f].mean(axis=1), axis=1) > 0
    return {
        "vertices": len(v[0]),
        "triangles": len(f),
        "area_m2": round(float(area.sum() * 0.5), 6),
        "winding_mismatch": int(wrong.sum()),
        "degenerate": int((area < 1e-12).sum()),
    }


def inventory(src):
    return {
        p.relative_to(src).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(src.rglob("*"))
        if p.is_file()
    }


def run(src, out, bake_uv2, size=1024):
    src, out = src.resolve(), out.resolve()
    if out.exists() or out.is_relative_to(src) or src.is_relative_to(out):
        raise ValueError("Choose a new output directory outside the source")
    matches = [
        key for key, (slug, _, _) in PROFILES.items() if (src / "Ego" / slug / "Meshes").is_dir()
    ]
    if len(matches) != 1:
        raise ValueError("Expected one supported vehicle resource tree")
    model = matches[0]
    slug, prefix, expected = PROFILES[model]
    root = src / "Ego" / slug / "Meshes"
    if not root.is_dir() or any(p.is_symlink() for p in src.rglob("*")):
        raise ValueError("Expected the original resources without symlinks")
    before = inventory(src)
    meshes = {}
    originals = {}
    for path in sorted(root.glob("*.mesh")):
        surfaces = list(load(path))
        if not surfaces:
            raise ValueError("No triangle surfaces in " + str(path))
        meshes[path.name] = [shape_stats(v) for v in surfaces]
        name = path.stem.removeprefix(prefix)
        if name in expected:
            if len(surfaces) != 1 or 3 not in surfaces[0] or 4 not in surfaces[0]:
                raise ValueError("Unexpected opaque mesh format: " + name)
            if len(surfaces[0][8]) != expected[name]:
                raise ValueError("Expected original triangle count for " + name)
            originals[name] = surfaces[0]
    if set(originals) != set(expected):
        raise ValueError("Full-resolution source missing an opaque mesh")
    report = {
        "source_sha256": before,
        "meshes": meshes,
        "stored_triangles": sum(s["triangles"] for group in meshes.values() for s in group),
        "opaque_triangles": sum(expected.values()),
        "model": model,
    }
    out.mkdir(parents=True)
    if bake_uv2:
        import bake

        report["uv2"] = bake.build(originals, out, size=size, prefix=prefix)
    if before != inventory(src):
        raise RuntimeError("Source changed while processing")
    report["source_unchanged"] = True
    (out / "stats.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        "Verified original inputs:",
        len(meshes),
        "meshes,",
        report["stored_triangles"],
        "stored triangles",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True, help="Original vehicle resources folder"
    )
    parser.add_argument("--out", type=Path, required=True, help="New path outside the source")
    parser.add_argument(
        "--bake", action="store_true", help="Write a detached UV2 prototype and texture"
    )
    parser.add_argument(
        "--size", type=int, choices=[1024, 2048], default=1024, help="UV2 texture dimensions"
    )
    opts = parser.parse_args()
    run(opts.source, opts.out, opts.bake, opts.size)
