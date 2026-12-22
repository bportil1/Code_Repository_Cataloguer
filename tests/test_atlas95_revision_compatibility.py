"""Declared version compatibility is independent of source freshness."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from code_analyzer.revision_compatibility import inspect_revision_compatibility, inspect_retained_compatibility
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError


class RevisionCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.index = SourceIndex(self.root)

    def analyze(self, language, name, source, **options):
        (self.root / name).write_text(source, encoding='utf-8')
        scope = resolve_source_scope(self.root, {'mode':'repository','language':language})
        return analyze_and_index_group(self.index, {'scope':scope['scope'],
            'selection_id':scope['selection_id'], **options})

    def test_current_1995_and_python(self):
        group = self.analyze('atlas', 'a.as', " 100001 BEGIN, ATLAS PROGRAM 'P' $",
                             dialect={'profile':'ieee-716-1995'})
        report = inspect_retained_compatibility(self.index, group['analysis_revision'],
            snapshot_id=group['analysis_snapshot']['snapshot_id'])
        self.assertEqual(report['status_counts'], {'declared_compatible':1}, report['files'])
        self.assertEqual(report['files'][0]['standard_profile'], 'ieee-716-1995')
        self.assertFalse(report['behavioral_equivalence_verified'])
        self.assertFalse(report['migration_performed'])
        python = self.analyze('python', 'a.py', 'def f():\n    return 1\n')
        report = inspect_revision_compatibility(python)
        self.assertEqual(report['status_counts'], {'declared_compatible':1}, report['files'])

    def test_generic_and_1989_profiles(self):
        group = self.analyze('atlas', 'a.as', 'FINISH$', dialect={'profile':'ieee-716-1989'})
        self.assertEqual(inspect_revision_compatibility(group)['status_counts'], {'declared_compatible':1})
        generic = self.analyze('atlas', 'a.as', 'END$')
        self.assertEqual(inspect_revision_compatibility(generic)['status_counts'], {'declared_compatible':1})

    def test_mismatched_versions_and_view_revision(self):
        group = deepcopy(self.analyze('atlas', 'a.as', " 100001 BEGIN, ATLAS PROGRAM 'P' $",
                                      dialect={'profile':'ieee-716-1995'}))
        response = group['files'][0]['analysis']
        response['snapshot']['provider_contract'] = 'future.contract@9'
        response['snapshot']['provider_artifact']['configuration']['standard_profile']['profile_revision'] = 999
        response['source_sequence_view']['source_revision'] = 'different'
        report = inspect_revision_compatibility(group)
        self.assertEqual(report['files'][0]['status'], 'incompatible')
        codes = {f['code'] for f in report['files'][0]['findings']}
        self.assertTrue({'unsupported_provider_contract','profile_revision_differs','view_revision_mismatch'} <= codes)

    def test_snapshot_identity_and_historical_source(self):
        group = self.analyze('python', 'a.py', 'x=1\n')
        rev, sid = group['analysis_revision'], group['analysis_snapshot']['snapshot_id']
        with self.assertRaises(SourceIndexError):
            inspect_retained_compatibility(self.index, rev, snapshot_id='0'*64)
        (self.root / 'a.py').write_text('x=2\n')
        with self.assertRaises(SourceIndexError):
            inspect_retained_compatibility(self.index, rev, snapshot_id=sid)
        report = inspect_retained_compatibility(self.index, rev, snapshot_id=sid, allow_historical=True)
        self.assertEqual(report['source_status']['state'], 'stale')
        self.assertEqual(report['status_counts'], {'declared_compatible':1})


if __name__ == '__main__':
    unittest.main()
