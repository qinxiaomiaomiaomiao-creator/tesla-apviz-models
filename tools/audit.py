#!/usr/bin/env python3
"""Audit the Godot 3.2 model overlays without the factory package or renderer.

Use python3 tools/audit.py [--baseline] [--json] REPO. Strict by default.
Python < 3.14 needs zstandard. All sizes are bytes. download_bytes counts each
physical model/preview file once, including a shared day/night tire image. It
does not predict ZIP size or account for client caching. texture_bytes assumes
the encoded pixel format is supported by the GPU, including all stored mips.

stored_triangles sums every .mesh once. drawn_triangles and visible_instances
estimate the initial Model_3 scene with inherited visibility, including visible
placeholders, four mounted wheels and four brakes. Axle.gd selects one child
per corner. Excludes factory geometry, later light changes, other script effects,
occlusion and driver overhead. No device performance is inferred.
"""
import argparse
import hashlib
import io
import json
import os
import re
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    from compression import zstd
except ImportError:
    try:
        import zstandard as zstd
    except ImportError:
        sys.exit("Install zstandard with python3 -m pip install zstandard==0.25.0")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def decompress_mesh(data):
    """Godot FileAccessCompressed: RSCC, mode, block size, size, block lengths."""
    if data.startswith(b'RSRC'):
        return data
    magic, mode, block, size = struct.unpack_from('<4sIII', data)
    check((magic, mode) == (b'RSCC', 2), "expected RSRC or zstd RSCC")
    check(512 <= block <= 2**20 and 0 < size <= 64 * 2**20, "invalid block or mesh size")
    count = size // block + 1
    lengths = struct.unpack_from(f'<{count}I', data, 16)
    pos = 16 + count * 4
    check(pos + sum(lengths) + 4 == len(data) and data.endswith(b'RSCC'), "broken block table")
    out = bytearray()
    for length in lengths:
        with zstd.open(io.BytesIO(data[pos:pos + length]), 'rb') as stream:
            chunk = stream.read(block + 1)
        check(len(chunk) == min(block, size - len(out)), "wrong zstd block length")
        pos += length
        out.extend(chunk)
    return out


class Reader:
    """Little-endian Godot 3 binary resource subset used by the mesh exporter."""
    def __init__(self, data):
        self.data = memoryview(data)
        self.pos = 4 if data.startswith(b'RSRC') else 0

    def take(self, n):
        self.pos += n
        check(self.pos <= len(self.data), "truncated resource")
        return self.data[self.pos-n:self.pos]

    def u32(self):
        return struct.unpack('<I', self.take(4))[0]

    def string(self):
        return bytes(self.take(self.u32())).rstrip(b'\0').decode('utf-8')

    def variant(self):
        kind = self.u32()
        if kind == 3:  # int
            return self.u32()
        if kind == 5:
            return self.string()
        if kind == 15:  # AABB
            return self.take(24)
        if kind == 30 and self.u32() == 0:  # empty skeleton / blend shape arrays
            return []
        if kind == 31:  # PoolByteArray
            n = self.u32()
            return self.take((n + 3) & ~3)[:n]
        raise ValueError(f"unsupported ArrayMesh variant {kind}")


def mesh(data):
    r = Reader(decompress_mesh(data))
    check(r.u32() == 0 and r.u32() == 0 and r.u32() == 3, "expected little-endian Godot 3")
    r.u32()  # minor version
    check(r.u32() == 3 and r.string() == 'ArrayMesh', "unsupported mesh format")
    r.take(8 + 14 * 4)  # import offset, reserved fields
    names = [r.string() for _ in range(r.u32())]
    check(r.u32() == 0 and r.u32() == 1, "expected one standalone ArrayMesh")
    r.string()  # local resource name
    offset, = struct.unpack('<Q', r.take(8))
    check(r.pos == offset and r.string() == 'ArrayMesh', "bad mesh offset or type")
    vertices = triangles = surfaces = 0
    for _ in range(r.u32()):
        key = names[r.u32()]
        if key == 'resource_name':  # Optional in the original F1 exports.
            check(isinstance(r.variant(), str), "invalid resource name")
            continue
        check(key == f'surfaces/{surfaces}' and r.u32() == 26, "expected surface dictionary")
        surfaces += 1
        values = {r.variant(): r.variant() for _ in range(r.u32())}
        v = values['vertex_count']
        n = values.get('index_count', 0)
        check(v > 0 and len(values['array_data']) % v == 0 and len(values['array_data']) > 0,
              "invalid vertex buffer")
        check(values['primitive'] == 4 and (n or v) % 3 == 0, "expected triangle list")
        if n:
            indices = values['array_index_data']
            width = 2 if v < 65536 else 4
            check(len(indices) == n * width, "invalid index buffer")
            check(max(indices.cast('H' if width == 2 else 'I')) < v, "out-of-range index")
        vertices += v
        triangles += (n or v) // 3
    check(surfaces > 0, "empty ArrayMesh")
    check(r.take(4) == b'RSRC' and r.pos == len(r.data), "bad resource trailer")
    return dict(surfaces=surfaces, vertices=vertices, triangles=triangles)


# Godot 3.2.2 Image::Format -> (name, block side, bytes per block).
FORMATS = {
    0: ('L8', 1, 1), 1: ('LA8', 1, 2), 2: ('R8', 1, 1), 3: ('RG8', 1, 2),
    4: ('RGB8', 1, 3), 5: ('RGBA8', 1, 4), 6: ('RGBA4444', 1, 2),
    7: ('RGBA5551', 1, 2), 17: ('DXT1', 4, 8), 18: ('DXT3', 4, 16), 19: ('DXT5', 4, 16),
}


def texture(data):
    magic, width, _, height, _, flags, fmt = struct.unpack_from('<4sHHHHII', data)
    check(magic == b'GDST' and width and height, "bad GDST header")
    check(not fmt & (3 << 20), "PNG/WebP-encoded StreamTexture is unsupported")
    name, block, size = FORMATS[fmt & ((1 << 20) - 1)]
    mipmaps = bool(fmt & (1 << 23))
    w, h, total = width, height, 0
    while True:
        total += ((w + block - 1) // block) * ((h + block - 1) // block) * size
        if not mipmaps or w == h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    check(total + 20 == len(data), f"invalid GDST payload, expected {total} bytes")
    return dict(width=width, height=height, format=name, mipmaps=mipmaps,
                mip_filter=bool(flags & 1), texture_bytes=total)


def scene_counts(scenes, meshes):
    """Model_3 overlay layout. Reject unsupported local geometry rather than skip it."""
    wheel_counts = Counter()

    def scan(path, corner=None):
        text = scenes[path]
        refs = {}

        def field(pattern, body):
            match = re.search(pattern, body, re.M)
            check(match, f"{path}: missing {pattern}")
            return match[1]

        for header in re.findall(r'^\[ext_resource (.*)\]$', text, re.M):
            rid = field(r'\bid=(\d+)', header)
            refs[rid] = field(r'\bpath="res://([^"]+)"', header)

        def ref(body, key):
            return refs[field(rf'\b{key}\s*=\s*ExtResource\(\s*(\d+)\s*\)', body)]

        nodes = re.split(r'^\[node ', text, flags=re.M)[1:]
        root = nodes[0]
        axle = corner and 'script =' in root and ref(root, 'script').endswith('/Axle.gd')
        visible = {}
        parts = Counter()
        for i, node in enumerate(nodes):
            header, _, body = node.partition(']')
            attr = dict(re.findall(r'(\w+)="([^"]*)"', header))
            name = attr['name']
            parent = attr.get('parent', '.')
            key = '.' if not i else name if parent == '.' else f'{parent}/{name}'
            shown = not re.search(r'^visible\s*=\s*false\b', body, re.M)
            if axle and parent == '.' and i:
                shown = name == corner
            visible[key] = shown and (not i or visible[parent])
            if re.search(r'\binstance\s*=', header):
                check(ref(header, 'instance') not in scenes,
                      f"{path}: nested local scene not supported")
            if attr.get('type') == 'MeshInstance' and visible[key]:
                resource = ref(body, 'mesh')
                check(resource in meshes, f"{path}: unmeasured mesh {resource}")
                parts[resource] += 1
        if corner:
            check(parts, f"{path}: no visible mesh at {corner}")
            return parts

        wheel = field(r'wheel_model_path_override\s*=\s*"res://([^"]+)"', root)
        brakes = 'perf' if re.search(r'has_perf_brakes\s*=\s*true', root) else 'standard'
        for code, suffix in [('LF', 'front_left'), ('RF', 'front_right'),
                             ('LR', 'rear_left'), ('RR', 'rear_right')]:
            for kind, subscene in [('wheel', wheel), ('brake', ref(root, f'brakes_{brakes}_{suffix}'))]:
                mount = field(rf'{code.lower()}_{kind}_path\s*=\s*NodePath\("([^"]+)"\)', root)
                if visible[mount]:
                    items = scan(subscene, code)
                    parts.update(items)
                    if kind == 'wheel':
                        wheel_counts.update(items)
        return parts

    counts = scan('Ego/3/Model_3.tscn')
    for path, item in meshes.items():
        item['visible_instances'] = counts[path]

    def total(items):
        return sum(meshes[p]['triangles'] * n for p, n in items.items())

    return dict(visible_instances=sum(counts.values()), drawn_triangles=total(counts),
                wheel_triangles=total(wheel_counts))


def check_paths(repo):
    for folder, dirs, files in os.walk(repo):
        if Path(folder) == repo and '.git' in dirs:
            dirs.remove('.git')
        for name in files + dirs:
            p = Path(folder) / name
            check(p.suffix.lower() != '.zip', f"ZIP not allowed: {p}")
            if p.relative_to(repo).parts[0] == 'models':
                check(not p.is_symlink(), f"symlink not allowed: {p}")


def inspect(repo, model, groups, budgets):
    ident = model['id']
    check(re.fullmatch('[a-z0-9]+', ident), "invalid model id")
    check(model['root'] == f'models/{ident}/resources' and model['pictures'] == f'models/{ident}/preview',
          f"{ident}: unexpected model directory")
    meshes, textures, scenes = {}, {}, {}
    sizes = Counter()
    directory = repo / 'models' / ident
    for path in sorted(directory.rglob('*')):
        if not path.is_file():
            continue
        section, _, name = path.relative_to(directory).as_posix().partition('/')
        check(section == 'preview' or section == 'resources' and name.startswith(('Ego/', '.import/')),
              f"unexpected file in model: {path}")
        data = path.read_bytes()
        sizes[section] += len(data)
        digest = hashlib.sha256(data).hexdigest()
        groups[(digest, len(data))].append(path.relative_to(repo).as_posix())
        if section == 'resources':
            try:
                if name.endswith('.mesh'):
                    meshes[name] = mesh(data)
                elif name.endswith('.stex'):
                    textures[name] = texture(data)
                elif name.endswith('.tscn'):
                    scenes[name] = data.decode()
            except (ValueError, KeyError, IndexError, EOFError, struct.error, zstd.ZstdError) as e:
                raise ValueError(f"{path}: {e}") from e
    check(meshes and textures and sizes['preview'], f"{ident}: missing assets")
    try:
        scene = scene_counts(scenes, meshes)
    except (KeyError, IndexError, ValueError) as e:
        raise ValueError(f"{ident}: scene error: {e}") from e
    return dict(
        **scene,
        stored_triangles=sum(m['triangles'] for m in meshes.values()),
        max_mesh_vertices=max(m['vertices'] for m in meshes.values()),
        texture_bytes=sum(t['texture_bytes'] for t in textures.values()),
        without_mipmaps=sum(not (t['mipmaps'] and t['mip_filter']) for t in textures.values()),
        outside_formats=sum(t['format'] not in budgets['texture_formats'] for t in textures.values()),
        model_bytes=sizes['resources'], preview_bytes=sizes['preview'],
        download_bytes=sizes['resources'] + sizes['preview'], meshes=meshes, textures=textures,
    )


def violations(models, budgets, baseline):
    errors, exceptions = [], []
    for ident, model in models.items():
        allowed = budgets['baseline'].get(ident, {}) if baseline else {}
        for key, limit in budgets['limits'].items():
            actual = model[key]
            if actual > limit:
                message = f"{ident}: {key} {actual} > {limit}"
                ceiling = allowed.get(key, limit)
                if actual <= ceiling:
                    exceptions.append(f"{message} (baseline {ceiling})")
                else:
                    errors.append(message + (f" (baseline {ceiling})" if ceiling != limit else ""))
    return errors, exceptions


def audit(repo, baseline=False):
    check_paths(repo)
    budgets = json.loads((repo / 'budgets.json').read_text(encoding='utf-8'))
    manifest = json.loads((repo / 'apviz.json').read_text(encoding='utf-8'))
    models = {}
    groups = defaultdict(list)
    for model in manifest['models']:
        ident = model['id']
        check(ident not in models, f"duplicate id: {ident}")
        models[ident] = inspect(repo, model, groups, budgets)
    check(models and set(models) == {p.name for p in (repo/'models').iterdir() if p.is_dir()},
          "model directories and manifest ids do not match")
    duplicates = [dict(sha256=digest, paths=paths, redundant_bytes=(len(paths)-1)*size)
                  for (digest, size), paths in groups.items() if len(paths) > 1]
    duplicates.sort(key=lambda d: -d['redundant_bytes'])
    errors, exceptions = violations(models, budgets, baseline)
    return dict(models=models, duplicates=duplicates, redundant_bytes=sum(d['redundant_bytes'] for d in duplicates),
                errors=errors, exceptions=exceptions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', nargs='?', default='.', type=Path)
    parser.add_argument('--baseline', action='store_true', help='allow existing per-model overages only')
    parser.add_argument('--json', action='store_true', help='include per-mesh, texture and duplicate details')
    args = parser.parse_args()
    try:
        report = audit(args.repo, args.baseline)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as e:
        sys.exit(f"audit failed: {e}")
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("id             stored     drawn  wheels  visible  maxVerts   texture     model   preview  download")
        for ident, m in report['models'].items():
            print(f"{ident:12} {m['stored_triangles']:8} {m['drawn_triangles']:9} {m['wheel_triangles']:7} "
                  f"{m['visible_instances']:8} {m['max_mesh_vertices']:9} {m['texture_bytes']:9} "
                  f"{m['model_bytes']:9} {m['preview_bytes']:9} {m['download_bytes']:9}")
        print(f"Duplicates: {len(report['duplicates'])} groups, {report['redundant_bytes']} redundant bytes")
        for key in ('exceptions', 'errors'):
            for item in report[key]:
                print(f"{key}: {item}")
    return int(bool(report['errors']))


if __name__ == '__main__':
    sys.exit(main())
