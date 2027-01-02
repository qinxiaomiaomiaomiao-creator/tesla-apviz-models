"""Keep the original meshes and two-sided materials when improving lighting."""
import hashlib
import re
import unittest
from pathlib import Path

from tools import audit

REPO = Path(__file__).resolve().parents[1]
# Asset directory, stored triangles, static drawn triangles and original meshes.
# The Mission S HQ 5 reference is the full-resolution 0.3 geometry.
ORIGINALS = {
    'missionshq4': ('MissionS', 383744, 408441,
                    '6c0e2c183dea64ef70256ad99303d8ac6d212266e69ae6417cca39b5911b417d'),
    'huayra': ('Huayra', 331856, 319570,
               'ad8e8b535b099e1fd0d9b89885b7bdd418f8b1075f51701dc1617953361c5ecb'),
    'g63': ('AMGG63', 282818, 276680,
            '97d700808e1839d6e4dce0ef2c94939213835093b2506b55d266a80c11de8d5f'),
    'fxxkevo': ('FXXKEvo', 268659, 263817,
                '0e5282883cf45ec1eb812a9e86e24230654825da34a89b5bdddd600b715d26fd'),
    'fxxkice': ('FXXKIce', 269531, 264689,
                'cc27457234a7a8be17f27e5b38cea54f831ab1d1be9ee680da2eb7216581329e'),
}
STUDIO = ('studio', 'studio1', 'studio2', 'studio3', 'studio4')
TEXTURES = {name: (512, 512, 'DXT1') for name in STUDIO}
TEXTURES.update(twill=(128, 128, 'DXT1'), contact=(1024, 512, 'DXT5'))
SAMPLERS = {
    'Body': STUDIO + ('twill',), 'Glass': STUDIO[:2], 'Shadow': ('contact',),
    'Glow': (), 'Lamp': (), 'RearFog': (),
}


class Detail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = audit.audit(REPO, baseline=True)['models']

    def test_original_geometry_and_instance_counts(self):
        for car, (_, stored, drawn, original) in ORIGINALS.items():
            with self.subTest(car=car):
                model = self.models[car]
                self.assertEqual(model['stored_triangles'], stored)
                self.assertEqual(model['drawn_triangles'], drawn)
                # Include resource names and all baked attributes, ignoring zstd level.
                digest = hashlib.sha256()
                for path in sorted(model['meshes']):
                    raw = (REPO / 'models' / car / 'resources' / path).read_bytes()
                    digest.update(path.encode() + b'\0' + hashlib.sha256(audit.decompress_mesh(raw)).digest())
                self.assertEqual(digest.hexdigest(), original)

    def test_full_mip_chains_and_distinct_studio_levels(self):
        for car, (directory, *_) in ORIGINALS.items():
            with self.subTest(car=car):
                textures = self.models[car]['textures']
                paths = {name: f'Ego/{directory}/HQ/{name.capitalize()}.stex' for name in TEXTURES}
                self.assertEqual(set(textures), set(paths.values()))
                levels = set()
                for name, path in paths.items():
                    # audit.texture also checks every mip level fits in the payload.
                    t = textures[path]
                    self.assertEqual((t['width'], t['height'], t['format']), TEXTURES[name], path)
                    self.assertTrue(t['mipmaps'] and t['mip_filter'], path)
                    if name in STUDIO:
                        raw = (REPO / 'models' / car / 'resources' / path).read_bytes()
                        levels.add(hashlib.sha256(raw[20:]).digest())  # Skip GDST header.
                self.assertEqual(len(levels), len(STUDIO))

    def test_two_sided_shaders_and_texture_bindings(self):
        for car, (directory, *_) in ORIGINALS.items():
            root = REPO / 'models' / car / 'resources' / 'Ego' / directory
            prefix = 'MS_' if car == 'missionshq4' else ''
            for kind, slots in SAMPLERS.items():
                with self.subTest(car=car, material=kind):
                    stem = prefix + kind
                    shader = (root / f'{stem}.shader').read_text(encoding='utf-8')
                    shader = re.sub(r'//[^\n]*|/\*.*?\*/', '', shader, flags=re.S)
                    self.assertRegex(shader, r'\brender_mode\b[^;]*\bcull_disabled\b')
                    self.assertCountEqual(re.findall(r'\buniform\s+sampler2D\s+(\w+)', shader), slots)
                    self.assertEqual(set(re.findall(r'\btexture\s*\(\s*(\w+)\s*,', shader)), set(slots))
                    if kind == 'Body':
                        self.assertIn('COLOR.a', shader)
                        self.assertNotRegex(shader, r'\bUV2\b')
                    if kind == 'Shadow':
                        self.assertRegex(shader, r'\btexture\s*\(\s*contact\s*,[^;]+\)\s*\.a\b')

                    material = (root / f'{stem}.tres').read_text(encoding='utf-8')
                    refs = {rid: (ty, path) for path, ty, rid in re.findall(
                        r'\[ext_resource path="res://([^"]+)" type="(\w+)" id=(\d+)\]', material)}
                    bindings = {key: refs[rid] for key, rid in re.findall(
                        r'^(shader(?:_param/\w+)?)\s*=\s*ExtResource\(\s*(\d+)\s*\)', material, re.M)}
                    expected = {'shader': ('Shader', f'Ego/{directory}/{stem}.shader')}
                    for slot in slots:
                        texture = f'Ego/{directory}/HQ/{slot.capitalize()}.stex'
                        expected[f'shader_param/{slot}'] = ('StreamTexture', texture)
                    self.assertEqual(bindings, expected)
