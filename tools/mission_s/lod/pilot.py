"""Isolated Mission S HQ5 LOD pilot for the Godot 3.2.2 GLES2 preview fixture."""

import argparse
import ctypes as C
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import meshoptimizer as mo
import numpy as np
import zstandard as zstd

HERE = Path(__file__).resolve().parent
SUB = Path("Ego/MissionS")
BUDGET = {
    "Body": 22500,
    "Body2": 22500,
    "Body3": 14000,
    "Wheel": 7900,
    "Brake_F": 900,
    "Brake_R": 900,
    "DoorL": 3500,
    "DoorR": 3500,
    "Hood": 4900,
    "Trunk": 2700,
    "MirrorL": 800,
    "MirrorR": 800,
    "Body_Glass": 3500,
    "WindowL": 900,
    "WindowR": 900,
    "Ground": 512,
}
GLASS = {"Body_Glass", "WindowL", "WindowR"}
OPAQUE = set(BUDGET) - GLASS - {"Ground"}
# Explicit signature needed by the experimental 0.2.30a0 binding on arm64.
mo.simplifier.lib.meshopt_simplifyWithAttributes.argtypes = [
    C.c_void_p,
    C.c_void_p,
    C.c_size_t,
    C.c_void_p,
    C.c_size_t,
    C.c_size_t,
    C.c_void_p,
    C.c_size_t,
    C.c_void_p,
    C.c_size_t,
    C.c_void_p,
    C.c_size_t,
    C.c_float,
    C.c_uint,
    C.c_void_p,
]
mo.simplifier.lib.meshopt_simplifyWithAttributes.restype = C.c_size_t


def load(path):
    """Restricted RSCC decoder. Reads only the tested v3 stream layout."""
    if path.stat().st_size > 16_000_000:
        raise ValueError("Unexpected HQ5 mesh size")
    b = path.read_bytes()
    kind, block, n = struct.unpack_from("<3I", b, 4)
    if not (b[:4] == b[-4:] == b"RSCC" and kind == 2 and block == 4096 and 0 < n < 16_000_000):
        raise ValueError("Not a supported HQ5 mesh: " + str(path))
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


def simplify(name, v):
    idx = v[8].ravel()
    out = np.empty_like(idx)
    info = np.zeros(1, "f")
    weights = (
        [0.018 if name == "Wheel" else 0.024] * 3
        + [0.05] * 3
        + [0.008 if name == "Wheel" else 0.025]
    )
    if 4 in v:
        weights += [0.20, 0.20]
    packed = np.ascontiguousarray(np.column_stack([v[i] for i in [1, 3, 4] if i in v]), "f")
    # Prioritize the reflective spoke faces, polished rim and center crest.
    lock = None
    if name == "Wheel":
        red = v[3][:, 0]
        lock = ((red > 0.8) | ((red > 0.65) & (v[0][:, 2] >= 0.13))).astype("B")
    n = mo.simplify_with_attributes(
        out,
        idx,
        np.ascontiguousarray(v[0]),
        packed,
        np.array(weights, "f"),
        target_index_count=BUDGET[name] * 3,
        target_error=0.01,
        options=mo.SIMPLIFY_ERROR_ABSOLUTE,
        result_error=info,
        vertex_lock=lock,
    )
    if not n or n % 3:
        raise ValueError("Bad simplification: " + name)
    used, ix = np.unique(out[:n], return_inverse=True)
    small = {k: t[used] for k, t in v.items() if k != 8}
    small[8] = ix.astype("I").reshape(-1, 3)
    return small, float(info[0])


def pack(folder, arrays, godot):
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        tmp = Path(temp)
        shutil.copyfile(HERE / "pack.gd", tmp / "pack.gd")
        (tmp / "project.godot").write_text(
            'config_version=4\n[application]\nconfig/name="HQ5 local pilot"\n'
        )
        spec = {}
        for name, v in arrays.items():
            nv = len(v[0])
            if not (0 < nv <= 65535 and v[8].max() < nv):
                raise ValueError("Bad topology")
            spec[name] = {"keys": sorted(v)}
            with (tmp / (name + ".bin")).open("wb") as f:
                for key in sorted(v):
                    a = v[key]
                    if not np.isfinite(a).all():
                        raise ValueError("Nonfinite data")
                    if key == 8:
                        a = a.ravel()
                    elif len(a) != nv:
                        raise ValueError("Mismatched attribute")
                    payload = a.astype("<i4" if key == 8 else "<f4").tobytes()
                    tag = {0: 25, 1: 25, 3: 26, 4: 24, 5: 24, 8: 21}[key]
                    f.write(struct.pack("<III", len(payload) + 8, tag, len(a)) + payload)
        (tmp / "spec.json").write_text(json.dumps(spec))
        proc = subprocess.run(
            [
                str(godot.resolve()),
                "--path",
                temp,
                "--video-driver",
                "GLES3",
                "--audio-driver",
                "Dummy",
                "--no-window",
                "-s",
                "pack.gd",
            ],
            check=False,
            cwd=tmp,
            env=dict(os.environ, LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8"),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=80,
        )
        print(proc.stdout[-1000:])
        if proc.returncode or "PACK_OK" not in proc.stdout or "ERROR:" in proc.stdout:
            raise RuntimeError("Godot mesh pack failed")
        for name in arrays:
            shutil.copyfile(
                tmp / (name + ".mesh"), folder / SUB / "Meshes" / ("MS_" + name + ".mesh")
            )


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Full-resolution Mission S HQ5 resources directory",
    )
    parser.add_argument("--out", type=Path, required=True, help="A new folder outside the source")
    parser.add_argument(
        "--godot", type=Path, required=True, help="Path to desktop Godot 3.2.2 editor binary"
    )
    parser.add_argument(
        "--bake",
        action="store_true",
        help="Create UV2 and transfer high-density ambient occlusion and material fields",
    )
    opts = parser.parse_args()
    dest = opts.out.resolve()
    src = opts.source.resolve()
    if dest.is_relative_to(src) or src.is_relative_to(dest) or dest.exists():
        raise ValueError("Choose a new empty output outside the source")
    if not (src / SUB / "MS_Body.shader").is_file():
        raise ValueError("Expected HQ5 resources")
    if not opts.godot.is_file():
        raise ValueError("Expected path to a Godot 3.2.2 executable")
    if any(p.is_symlink() for p in src.rglob("*")):
        raise ValueError("Refusing symbolic links in resources")
    if (src / SUB / "HQ/AOMetalRough.stex").exists():
        raise ValueError("Source already has an AO atlas")
    before = {}
    after = {}
    report = {"meshes": {}}
    original = {}
    reduced = {}
    for path in sorted((src / SUB / "Meshes").glob("*.mesh")):
        if not path.name.startswith("MS_"):
            raise ValueError("Unknown HQ5 mesh name: " + path.name)
        name = path.stem[3:]
        items = list(load(path))
        if not items:
            raise ValueError("Missing surfaces: " + path.name)
        before[name] = after[name] = sum(len(v[8]) for v in items)
        if name not in BUDGET:
            continue
        if len(items) != 1:
            raise ValueError("Refusing multi-surface mesh: " + name)
        v = original[name] = items[0]
        if 3 not in v or (name != "Ground" and 4 not in v):
            raise ValueError("Expected vertex color and material attributes: " + name)
        if len(v[8]) <= BUDGET[name]:
            raise ValueError("Expected full-resolution source mesh: " + name)
        w, err = simplify(name, v)
        reduced[name] = w
        after[name] = len(w[8])
        report["meshes"][name] = {
            "source": shape_stats(v),
            "simplified": shape_stats(w),
            "meshopt_attribute_error": round(err, 7),
            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        print(name, before[name], "->", after[name], round(err, 6), flush=True)
    if set(original) != set(BUDGET):
        raise ValueError("Missing a required mesh")

    def weighted(d):
        return sum(n * {"Wheel": 4, "Brake_F": 2, "Brake_R": 2}.get(k, 1) for k, n in d.items())

    report["all_mesh_variants"] = {"before": weighted(before), "after": weighted(after)}
    report["simplified_subtotal"] = {
        "before": weighted({k: before[k] for k in BUDGET}),
        "after": weighted({k: after[k] for k in BUDGET}),
    }
    report["unchanged_signals_and_placeholder"] = {
        k: v for k, v in before.items() if k not in BUDGET
    }
    print(
        "All variants, includes hidden signals (not a frame count):",
        report["all_mesh_variants"],
        flush=True,
    )
    dest.mkdir(parents=True, exist_ok=False)
    folder = dest / "resources"
    shutil.copytree(src, folder)
    if opts.bake:
        import bake

        report["atlas"] = bake.build(
            folder / SUB,
            {k: original[k] for k in sorted(OPAQUE)},
            reduced,
            dest / "AOMetalRough.png",
        )
        for k in OPAQUE:
            report["meshes"][k]["with_uv2"] = shape_stats(reduced[k])
    pack(folder, reduced, opts.godot)
    report["resources_bytes"] = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    print("Resources bytes:", report["resources_bytes"])
    (dest / "stats.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    build()
