"""Verify retained cross-file evidence and explicit unavailable resolution."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from code_analyzer.cross_file_verification import verify_cross_file_group, verify_cross_file_snapshot
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError


class CrossFileVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'main.as').write_text('CALL A$ CALL MISSING$')
        (self.root / 'one.as').write_text('PROCEDURE A$')
        (self.root / 'two.as').write_text('PROCEDURE A$')
        self.index = SourceIndex(self.root)

    def analyze(self, dialect):
        scope = resolve_source_scope(self.root, {'mode':'repository','language':'atlas'})
        return analyze_and_index_group(self.index, {'scope':scope['scope'],
            'selection_id':scope['selection_id'], 'dialect':dialect})

    def test_candidates_and_pairs(self):
        group = self.analyze({'symbols':{'profile':'illustrative'}})
        report = verify_cross_file_snapshot(self.index, group['analysis_revision'],
            snapshot_id=group['analysis_snapshot']['snapshot_id'])
        self.assertEqual(report['status'], 'consistent', report['issues'])
        self.assertEqual(report['counts']['candidate_edges'], 2)
        self.assertEqual(report['counts']['file_pairs'], 2)
        self.assertFalse(report['semantic_linkage_verified'])
        self.assertTrue(report['index_consistent'])

    def test_corrupt_endpoint_and_pair(self):
        group = deepcopy(self.analyze({'symbols':{'profile':'illustrative'}}))
        entry = group['graphs']['graph_view']
        cross = next(e for e in entry['evidence'] if e['kind'] == 'cross_file_edge')
        edge = next(e for e in entry['graph_view']['edges'] if e['id'] == cross['id'])
        edge['target'] = 'missing'
        pair = next(e for e in group['system_graph']['evidence'] if e['kind'] == 'file_pair')
        pair['candidate_edge_ids'] = ['missing']
        report = verify_cross_file_group(group)
        codes = {i['code'] for i in report['issues']}
        self.assertIn('cross_endpoint_mismatch', codes)
        self.assertIn('system_candidate_mismatch', codes)
        self.assertEqual(report['status'], 'integrity_issues')

    def test_1995_resolution_unavailable(self):
        (self.root / 'main.as').write_text(" 100001 BEGIN, ATLAS PROGRAM 'P' $")
        group = self.analyze({'profile':'ieee-716-1995'})
        report = verify_cross_file_group(group)
        self.assertEqual(report['status'], 'resolution_unavailable', report['issues'])
        self.assertEqual(report['counts']['candidate_edges'], 0)

    def test_historical_requires_explicit_flag(self):
        group = self.analyze({'symbols':{'profile':'illustrative'}})
        (self.root / 'main.as').write_text('CALL B$')
        kwargs = {'snapshot_id':group['analysis_snapshot']['snapshot_id']}
        with self.assertRaises(SourceIndexError):
            verify_cross_file_snapshot(self.index, group['analysis_revision'], **kwargs)
        report = verify_cross_file_snapshot(self.index, group['analysis_revision'], allow_historical=True, **kwargs)
        self.assertNotEqual(report['source_status']['state'], 'current')


if __name__ == '__main__':
    unittest.main()
