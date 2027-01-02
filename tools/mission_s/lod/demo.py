"""Build an offline Godot 3.2.2 GLES2 UV2 demo into a new external directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

from pilot import PROFILES, inventory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from audit import Reader, check, decompress_mesh, mesh

# Original layout: position float32x3, signed normalized byte normal + pad,
# RGBA8 vertex color, float16x2 material tags. UV2 adds two uncompressed floats.
FORMATS = (0x351B, 0x17D1B)  # Some source meshes also set flags for unused slots.
FORMAT_UV2 = {(f | (1 << 5)) & ~(1 << 14) for f in FORMATS}


def surfaces(path):
    data = path.read_bytes()
    count = mesh(data)['surfaces']  # Validate the complete resource before inspecting its buffers.
    r = Reader(decompress_mesh(data))
    r.take(20)
    r.string()
    r.take(64)
    names = [r.string() for _ in range(r.u32())]
    r.take(8)
    r.string()
    r.take(8)
    r.string()
    result = []
    for _ in range(r.u32()):
        if names[r.u32()] == 'resource_name':
            r.variant()
            continue
        check(r.u32() == 26, 'Expected a surface dictionary')
        result.append({r.variant(): r.variant() for _ in range(r.u32())})
    check(len(result) == count, f'Unexpected surface count in {path}')
    return result


def assemble(path, uv2, name, chunks, expected, stream):
    surface, = surfaces(path)
    check(surface['format'] in FORMATS, f'Unexpected vertex format in {path}')
    vertices = np.frombuffer(surface['array_data'], 'u1').reshape(-1, 24)
    faces = np.frombuffer(surface['array_index_data'], '<u2').reshape(-1, 3)
    check(len(faces) == expected and len(vertices) == surface['vertex_count'], f'Unexpected geometry: {name}')
    start = 0
    for i, chunk in enumerate(chunks):
        file = f'{name}.{i}.npz'
        check(chunk['file'] == file and chunk['first_triangle'] == start, f'Invalid chunk order: {file}')
        with np.load(uv2 / file, allow_pickle=False) as part:
            ids, idx, coords = part['source_vertex'], part['indices'], part['uv2']
        n, m = chunk['vertices'], chunk['triangles']
        check(0 < n <= 65535 and m > 0 and ids.shape == (n,) and ids.dtype == '<u2'
              and idx.shape == (m, 3) and idx.dtype == '<u2' and idx.max() < n
              and ids.max() < len(vertices), f'Invalid vertex map: {file}')
        check(coords.shape == (n, 2) and coords.dtype == '<f4' and np.isfinite(coords).all()
              and coords.min() >= 0 and coords.max() <= 1, f'Invalid UV2: {file}')
        check(np.array_equal(ids[idx], faces[start:start + m]), f'Triangle order or winding changed: {file}')
        stream.write(struct.pack('<II', n, idx.size))
        stream.write(np.hstack([vertices[ids], np.ascontiguousarray(coords).view('u1')]).tobytes())
        stream.write(idx.tobytes())
        start += m
    check(start == expected, f'Incomplete mesh: {name}')


def verify(path, count, stream):
    result = surfaces(path)
    check(len(result) == count, f'Missing surfaces: {path}')
    for s in result:
        n, m = struct.unpack('<II', stream.read(8))
        check(s['format'] in FORMAT_UV2 and s['vertex_count'] == n and s['index_count'] == m
              and s['array_data'] == stream.read(n * 32) and s['array_index_data'] == stream.read(m * 2),
              f'Vertex attributes, UV2 or indices changed after serialization: {path}')
    check(not stream.read(1), f'Extra surface in {path}')


def pack(temp, godot, names):
    # GLES2 cannot reliably read back packed GPU buffers for ResourceSaver.
    # Only serialization uses desktop GLES3. The saved assets target GLES2.
    shutil.copyfile(Path(__file__).with_name('demo.gd'), temp / 'demo.gd')
    (temp / 'meshes.json').write_text(json.dumps(names))
    (temp / 'project.godot').write_text('config_version=4\n[application]\nconfig/name="UV2 demo"\n')
    result = subprocess.run(
        [str(godot), '--path', str(temp), '--video-driver', 'GLES3', '--audio-driver', 'Dummy',
         '--no-window', '--resolution', '256x128', '-s', 'demo.gd'],
        env=dict(os.environ, LANG='en_US.UTF-8'), cwd=temp, timeout=90, capture_output=True, text=True)
    log = result.stdout + '\n' + result.stderr
    if (result.returncode or 'ERROR:' in log or 'Godot Engine v3.2.2.' not in log
            or 'OpenGL ES 3.0 Renderer:' not in log or f'UV2_OK {len(names)}' not in log):
        raise RuntimeError(log)


def bind_surfaces(resources, counts, body):
    seen = set()
    for scene in resources.rglob('*.tscn'):
        original = scene.read_text()
        refs = {rid: path for path, rid in re.findall(
            r'^\[ext_resource path="res://([^"]+)" .*?id=(\d+)\]', original, re.M)}
        nodes = re.split(r'(?=^\[node )', original, flags=re.M)
        for i, node in enumerate(nodes):
            link = re.search(r'^mesh = ExtResource\(\s*(\d+)\s*\)', node, re.M)
            if not link or refs[link[1]] not in counts:
                continue
            path = refs[link[1]]
            seen.add(path)
            binding = re.search(r'^material/0 = ExtResource\(\s*(\d+)\s*\)', node, re.M)
            check(binding and refs[binding[1]] == body and not re.search(r'^material/[1-9]', node, re.M),
                  f'Expected one Body material: {scene} {path}')
            extra = ''.join(f'\nmaterial/{j} = ExtResource( {binding[1]} )' for j in range(1, counts[path]))
            nodes[i] = node[:binding.end()] + extra + node[binding.end():]
        updated = ''.join(nodes)
        if updated != original:
            scene.write_text(updated)
    check(seen == set(counts), f'Unbound meshes: {set(counts) - seen}')


def bind_texture(root, prefix, atlas, texture, new_ao):
    with Image.open(texture) as image:
        check(image.mode == 'RGBA' and image.size == (atlas['width'], atlas['height']),
              'Expected an RGBA8 material map at the original atlas dimensions')
        # GDST flags: FILTER only. No mipmaps, wrapping or sRGB conversion.
        header = struct.pack('<4sIIII', b'GDST', image.width, image.height, 4, 5)
        (root / 'HQ/AOMetalRough.stex').write_bytes(header + image.tobytes())

    material = root / f'{prefix}Body.tres'
    text = material.read_text()
    check('load_steps=8 ' in text and ' id=8]' not in text and text.count('[resource]') == 1,
          'Expected the seven-reference Body material')
    declaration = f'[ext_resource path="res://Ego/{root.name}/HQ/AOMetalRough.stex" type="StreamTexture" id=8]'
    text = text.replace('load_steps=8 ', 'load_steps=9 ').replace('[resource]', declaration + '\n\n[resource]')
    material.write_text(text.rstrip() + '\nshader_param/ao_metal_rough = ExtResource( 8 )\n')

    shader = root / f'{prefix}Body.shader'
    text = shader.read_text()
    # Keep exact material classification on the original UV.x, including paint,
    # carbon and trim. Only continuous shading values use filtered texture data.
    text = text.replace('abs(metal-', 'abs(UV.x-')
    marker = 'uniform sampler2D twill;'
    old = '''float metal=clamp(UV.x,0.0,1.0);
    float rough=clamp(UV.y,0.08,0.72);
    float ao=COLOR.a;'''
    check(text.count(old) == text.count(marker) == 1, 'Unexpected Body shader')
    delta = '1.01' if new_ao else '0.02'
    text = text.replace(marker, marker + '\nuniform sampler2D ao_metal_rough;')
    shader.write_text(text.replace(old, f'''vec4 field = texture(ao_metal_rough, UV2);
    vec3 original = vec3(UV, COLOR.a);
    vec3 delta = abs(field.rga - original);
    bool valid = field.b > 0.92 && delta.r < 0.004 && delta.g < 0.004 && delta.b < {delta};
    vec3 material_fields = valid ? field.rga : original;
    float metal=clamp(material_fields.r,0.0,1.0);
    float rough=clamp(material_fields.g,0.08,0.72);
    float ao=material_fields.b;'''))


def build(source, uv2, out, godot, texture=None):
    source, uv2, out = source.resolve(), uv2.resolve(), out.resolve()
    check(not out.exists() and not any(out.is_relative_to(p) for p in (source, uv2)),
          'Choose a new output folder outside both inputs')
    check(source.is_dir() and not any(p.is_symlink() for p in source.rglob('*')),
          'Expected original resources without symlinks')
    stats = json.loads((uv2 / 'stats.json').read_text())
    slug, prefix, expected = PROFILES[stats['model']]
    atlas = stats['uv2']
    check(set(atlas['meshes']) == set(expected), 'Incomplete UV2 mesh selection')
    original = inventory(source)
    directory = f'Ego/{slug}'
    meshes = f'{directory}/Meshes'
    counts = {}
    override = texture is not None
    texture = texture or uv2 / 'AOMetalRough.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        temp = Path(tmp)
        (temp / 'source').mkdir()
        (temp / 'resources').mkdir()
        dest = temp / 'demo'
        resources = dest / 'resources'
        shutil.copytree(source, resources)
        for name, triangles in expected.items():
            file = prefix + name + '.mesh'
            key = f'{meshes}/{file}'
            check(original[key] == stats['source_sha256'][key], f'Mesh does not match bake: {key}')
            chunks = atlas['meshes'][name]['chunks']
            counts[key] = len(chunks)
            shutil.copyfile(source / key, temp / 'source' / file)
            with (temp / (file + '.bin')).open('wb') as stream:
                assemble(source / key, uv2, prefix + name, chunks, triangles, stream)
        pack(temp, godot.resolve(), [Path(key).name for key in counts])
        for key, count in counts.items():
            file = Path(key).name
            with (temp / (file + '.bin')).open('rb') as stream:
                verify(temp / 'resources' / file, count, stream)
            shutil.copyfile(temp / 'resources' / file, resources / key)
        bind_surfaces(resources, counts, f'{directory}/{prefix}Body.tres')
        bind_texture(resources / directory, prefix, atlas, texture, override)
        check(original == inventory(source), 'Source changed while preparing demo')
        report = dict(model=stats['model'], opaque_triangles=sum(expected.values()),
                      surfaces=counts, texture_sha256=hashlib.sha256(texture.read_bytes()).hexdigest(),
                      max_ao_delta=1.01 if override else 0.02, packed_attributes_verified=True,
                      uv2_float32=True, source_unchanged=True)
        (dest / 'demo.json').write_text(json.dumps(report, indent=2) + '\n')
        dest.rename(out)
    print(stats['model'], len(counts), 'meshes,', sum(counts.values()), 'surfaces,',
          sum(expected.values()), 'opaque triangles verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Full resolution vehicle resources')
    parser.add_argument('--uv2', type=Path, required=True, help='pilot.py --bake output for this vehicle')
    parser.add_argument('--out', type=Path, required=True, help='New directory outside both inputs')
    parser.add_argument('--godot', type=Path, required=True, help='Desktop Godot 3.2.2 with GLES3 for packing')
    parser.add_argument('--texture', type=Path, help='Same-layout RGBA8 replacement with independently baked AO')
    build(**vars(parser.parse_args()))
