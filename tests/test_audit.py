"""Regression checks for the Godot 3 model audit. Run from the repository root."""
import struct
import tempfile
import unittest
from pathlib import Path

from tools import audit


REPO = Path(__file__).resolve().parents[1]


class Resources(unittest.TestCase):
    def test_compressed_multi_surface_mesh_and_corruption(self):
        data = next((REPO / 'models/missionshq4').rglob('MS_FogF.mesh')).read_bytes()
        item = audit.mesh(data)
        self.assertEqual((item['triangles'], item['surfaces']), (1378, 2))
        with self.assertRaisesRegex(ValueError, "block table"):
            audit.mesh(data[:-10])
        with self.assertRaisesRegex(ValueError, "expected RSRC"):
            audit.mesh(b'junk' + data[4:])

    def test_mips_include_small_block_levels_and_non_square_images(self):
        # 8x4, 4x2, 2x1, 1x1 use two, one, one, one 4x4 blocks.
        for fmt, stride, name in ((17, 8, 'DXT1'), (19, 16, 'DXT5')):
            header = struct.pack('<4sHHHHII', b'GDST', 8, 0, 4, 0, 5, fmt | (1 << 23))
            tex = audit.texture(header + bytes(5 * stride))
            self.assertEqual((tex['format'], tex['texture_bytes']), (name, 5 * stride))
            self.assertTrue(tex['mipmaps'] and tex['mip_filter'])
            with self.assertRaisesRegex(ValueError, 'payload'):
                audit.texture(header + bytes(4 * stride))

    def test_rgba8_sampler_alone_is_not_a_mip_chain(self):
        data = struct.pack('<4sHHHHII', b'GDST', 2, 0, 1, 0, 5, 5) + bytes(8)
        tex = audit.texture(data)
        self.assertEqual(tex['format'], 'RGBA8')
        self.assertFalse(tex['mipmaps'])
        self.assertTrue(tex['mip_filter'])


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit.audit(REPO, baseline=True)

    def test_four_mounts_and_visibility_inherited_from_hidden_parent(self):
        mission = self.report['models']['missionshq4']
        by_name = {Path(k).name: v for k, v in mission['meshes'].items()}
        self.assertEqual(by_name['MS_Wheel.mesh']['visible_instances'], 4)
        self.assertEqual(mission['wheel_triangles'], 4 * by_name['MS_Wheel.mesh']['triangles'])
        for side in ('F', 'R'):
            self.assertEqual(by_name[f'MS_Brake_{side}.mesh']['visible_instances'], 2)
        self.assertEqual(by_name['MS_Reverse_L.mesh']['visible_instances'], 0)
        self.assertEqual(by_name['MS_DoorL.mesh']['visible_instances'], 1)

    def test_axle_selects_only_the_matching_corner(self):
        car = self.report['models']['g63']
        by_name = {Path(k).name: v for k, v in car['meshes'].items()}
        for code in ('FL', 'FR', 'RL', 'RR'):
            self.assertEqual(by_name[f'{code}.mesh']['visible_instances'], 1)
            self.assertEqual(by_name[f'Brake{code}.mesh']['visible_instances'], 1)
        self.assertEqual(car['wheel_triangles'], 4 * by_name['FL.mesh']['triangles'])

    def test_file_totals_and_duplicates(self):
        self.assertGreater(self.report['redundant_bytes'], 0)
        for ident, item in self.report['models'].items():
            files = (REPO / 'models' / ident).rglob('*')
            self.assertEqual(item['download_bytes'], sum(f.stat().st_size for f in files if f.is_file()))


class Guardrails(unittest.TestCase):
    def test_exact_allowance_does_not_waive_regressions_or_other_models(self):
        budgets = {'limits': {'drawn_triangles': 150000}, 'baseline': {'old': {'drawn_triangles': 170000}}}
        def run(ident, triangles, baseline=True):
            return audit.violations({ident: {'drawn_triangles': triangles}}, budgets, baseline)
        self.assertEqual(run('new', 150000), ([], []))
        errors, exceptions = run('old', 170000)
        self.assertFalse(errors)
        self.assertTrue(exceptions)
        self.assertTrue(run('old', 170001)[0])
        self.assertTrue(run('new', 150001)[0])
        self.assertTrue(run('old', 170000, False)[0])

    def test_reject_zip_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            archive = repo / 'factory.ZIP'
            archive.touch()
            with self.assertRaisesRegex(ValueError, 'ZIP'):
                audit.check_paths(repo)
            archive.unlink()
            (repo / 'models').symlink_to(repo)
            with self.assertRaisesRegex(ValueError, 'symlink'):
                audit.check_paths(repo)

    def test_reject_unexpected_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            model = {'id': 'car', 'root': 'models/car/resources', 'pictures': 'models/car/preview'}
            invalid = repo / model['root'] / 'mobile'
            invalid.mkdir(parents=True)
            (invalid / 'other.gd').touch()
            with self.assertRaisesRegex(ValueError, 'unexpected file'):
                audit.inspect(repo, model, {}, {})
            model['root'] = '../resources'
            with self.assertRaisesRegex(ValueError, 'unexpected model directory'):
                audit.inspect(repo, model, {}, {})


if __name__ == '__main__':
    unittest.main()
