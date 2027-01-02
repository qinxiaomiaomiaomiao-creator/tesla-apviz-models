"""Protect original wheel detail, per-corner routing and safe asset reuse."""
import hashlib
import re
import unittest
from pathlib import Path

from tools import audit

REPO = Path(__file__).resolve().parents[1]
CORNERS = ('FL', 'FR', 'RL', 'RR')
# Original triangle counts in CORNERS order. The shared Mission S mesh is drawn four times.
TRIANGLES = {
    'missionshq4': (18164,) * 4,
    'huayra': (19346, 19346, 19364, 19364),
    'g63': (24060,) * 4,
    'fxxkevo': (17631,) * 4,
    'fxxkice': (17631,) * 4,
}
# Hash the decompressed meshes in corner order (once for Mission S). This covers
# positions, normals, winding, baked AO, color and metal/roughness attributes
# while allowing lossless changes to the zstd compression level.
ORIGINAL = {
    'missionshq4': '1dc5343994afa3b23e1fe33f1d17e844d8b3972b4d1568179f7e749b88954a7f',
    'huayra': 'c6b0503b2756132692f113163d4cf705def17d3948663832872faf4718341b27',
    'g63': '026024d914672bf9c4122770a93d52127a573eed828e1bb23870a2f1b75ba1d8',
    'fxxkevo': '60b6846d3b2c316604aab4420fa736d41af17a913962ee4ec10468c1c4f068ff',
}
ORIGINAL['fxxkice'] = ORIGINAL['fxxkevo']


def wheel_scene(car):
    root = REPO / 'models' / car / 'resources'
    main = (root / 'Ego/3/Model_3.tscn').read_text(encoding='utf-8')
    path = re.search(r'^wheel_model_path_override\s*=\s*"res://([^"]+)"', main, re.M)[1]
    return root / path


class Wheels(unittest.TestCase):
    def test_full_resolution_and_one_drawn_wheel_per_mount(self):
        report = audit.audit(REPO, baseline=True)['models']
        for car, expected in TRIANGLES.items():
            with self.subTest(car=car):
                data = report[car]
                self.assertEqual(data['wheel_triangles'], sum(expected))
                directory = wheel_scene(car).parent / 'Meshes'
                names = ('MS_Wheel',) if car == 'missionshq4' else CORNERS
                digest = hashlib.sha256()
                for name, triangles in zip(names, expected):
                    path = directory / (name + '.mesh')
                    key = path.relative_to(REPO / 'models' / car / 'resources').as_posix()
                    mesh = data['meshes'][key]
                    self.assertEqual(mesh['triangles'], triangles)
                    self.assertEqual(mesh['visible_instances'], 4 if car == 'missionshq4' else 1)
                    digest.update(audit.decompress_mesh(path.read_bytes()))
                self.assertEqual(digest.hexdigest(), ORIGINAL[car], 'review changed geometry or baked attributes')

    def test_shared_material_and_correct_corner_selection(self):
        for car in TRIANGLES:
            with self.subTest(car=car):
                scene = wheel_scene(car).read_text(encoding='utf-8')
                paths = {rid: Path(path).name for path, rid in re.findall(
                    r'^\[ext_resource path="res://([^"]+)" .*?id=(\d+)\]', scene, re.M)}
                nodes = re.split(r'^\[node ', scene, flags=re.M)[1:]
                mission = car == 'missionshq4'
                if not mission:
                    script = re.search(r'^script = ExtResource\(\s*(\d+)\s*\)', nodes[0], re.M)
                    self.assertEqual(paths[script[1]], 'Axle.gd')
                routing = {}
                for node in nodes[1:]:
                    if 'type="MeshInstance"' not in node.splitlines()[0]:
                        continue
                    name = re.search(r'name="([^"]+)"', node)[1]
                    refs = dict(re.findall(r'^(mesh|material/0) = ExtResource\(\s*(\d+)\s*\)', node, re.M))
                    self.assertEqual(paths[refs['material/0']], 'MS_Body.tres' if mission else 'Body.tres')
                    self.assertNotIn(name, routing)
                    routing[name] = paths[refs['mesh']]
                # The scene uses LF/RF/LR/RR, whereas the exported meshes use FL/FR/RL/RR.
                expected = {'Mesh': 'MS_Wheel.mesh'} if mission else {c[::-1]: c + '.mesh' for c in CORNERS}
                self.assertEqual(routing, expected)

    def test_ferrari_paint_options_share_byte_identical_wheels(self):
        red, blue = (wheel_scene(car).parent / 'Meshes' for car in ('fxxkevo', 'fxxkice'))
        for code in CORNERS:
            with self.subTest(corner=code):
                name = code + '.mesh'
                self.assertEqual(hashlib.sha256((red / name).read_bytes()).digest(),
                                 hashlib.sha256((blue / name).read_bytes()).digest())
