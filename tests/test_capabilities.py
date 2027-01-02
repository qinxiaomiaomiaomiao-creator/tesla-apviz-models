"""Synthetic recordings and a synthetic named ArrayMesh; no vehicle data."""
import copy
import struct
import tempfile
import unittest
from pathlib import Path

from tools import audit
from tools import capabilities as cap

REPO = Path(__file__).resolve().parents[1]


def named_mesh():
    # The historical F1 RSRC writes resource_name in addition to surface properties.
    def word(n):
        return struct.pack('<I', n)

    def string(s):
        return word(len(s) + 1) + s.encode() + b'\0'

    def key(s):
        return word(5) + string(s)

    header = b'RSRC' + struct.pack('<5I', 0, 0, 3, 2, 3) + string('ArrayMesh') + bytes(64)
    header += word(2) + string('resource_name') + string('surfaces/0')
    header += word(0) + word(1) + string('local://1')
    header += struct.pack('<Q', len(header) + 8)
    resource = string('ArrayMesh') + word(2) + word(0) + key('Test')
    resource += word(1) + word(26) + word(3)
    resource += key('primitive') + word(3) + word(4)
    resource += key('vertex_count') + word(3) + word(3)
    resource += key('array_data') + word(31) + word(36) + bytes(36)
    return header + resource + b'RSRC'


class Capabilities(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = cap.plan(REPO)

    def setUp(self):
        self.data = copy.deepcopy(self.template)
        self.data['session'].update(firmware='test', renderer='test', view='test')
        for name in ('factory', cap.MISSION, cap.MISSION + '-simple'):
            run = self.data['probes'][name]['run']
            run.update(gear='P', seconds=60, mean_fps=20, first_frame_ms=400, errors=[], log='test')

    def test_named_rsrc(self):
        self.assertEqual(audit.mesh(named_mesh()), dict(surfaces=1, triangles=1, vertices=3))

    def test_no_measurements_are_inferred(self):
        report = copy.deepcopy(self.template)
        cap.compare(report)
        self.assertIsNone(report['probes']['factory']['static'])
        for ident, item in report['probes'].items():
            self.assertTrue(all(v is None for v in item['run'].values()))
            if ident != 'factory':
                self.assertIsNone(item['difference']['mean_fps'])

    def test_pair_against_same_mesh_and_ignore_supplied_static_values(self):
        simple = self.data['probes'][cap.MISSION + '-simple']
        simple['run']['mean_fps'] = 25
        simple['static']['drawn_triangles'] = 1
        report = copy.deepcopy(self.template)
        cap.record(report, self.data)
        cap.compare(report)
        item = report['probes'][cap.MISSION + '-simple']
        self.assertGreater(item['static']['drawn_triangles'], 1)
        self.assertEqual(item['difference'], dict(reference=cap.MISSION, mean_fps=5, first_frame_ms=0))

    def test_reject_invalid_runs_and_changed_models(self):
        for key, value in [('gear', 'D'), ('seconds', 59), ('mean_fps', float('nan')),
                           ('first_frame_ms', -1), ('errors', None), ('log', ''), ('mean_fps', True)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                cap.validate_run('factory', dict(self.data['probes']['factory']['run'], **{key: value}))
        self.data['probes'][cap.MISSION]['source_sha256'] = 'different content'
        with self.assertRaisesRegex(ValueError, 'source'):
            cap.record(copy.deepcopy(self.template), self.data)

    def test_only_explicit_guidance_with_clean_runs_produces_a_proposal(self):
        budgets = cap.load(REPO / 'budgets.json')
        with self.assertRaisesRegex(ValueError, 'guidance'):
            cap.proposal(self.data, budgets)
        bound = self.template['probes'][cap.MISSION]['static']['drawn_triangles']
        decision = dict(probe=cap.MISSION, limit=bound + 1, reason='test')
        self.data['budget_guidance']['drawn_triangles'] = decision
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            cap.proposal(self.data, budgets)
        decision['limit'] = bound
        result = cap.proposal(self.data, budgets)
        self.assertEqual(result['limits']['drawn_triangles'], bound)
        self.data['probes'][cap.MISSION]['run'].update(errors=['failed to render'], mean_fps=None)
        cap.compare(self.data)
        self.assertIsNone(self.data['probes'][cap.MISSION]['difference']['mean_fps'])
        with self.assertRaisesRegex(ValueError, 'successful'):
            cap.proposal(self.data, budgets)

    def test_outputs_cannot_overwrite_repo_or_records(self):
        with self.assertRaisesRegex(ValueError, 'outside'):
            cap.save(REPO / 'budgets.json', {}, REPO)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.json'
            cap.save(path, self.template, REPO)
            with self.assertRaises(FileExistsError):
                cap.save(path, {}, REPO)
            self.assertEqual(cap.load(path), self.template)
