"""Canonical export is portable and bound to the retained, audited snapshot."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError
from code_analyzer.structured_export import export_canonical_group, validate_canonical_export


class CanonicalExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'a.py').write_text('def f():\n    return 1\n', encoding='utf-8')
        scope = resolve_source_scope(self.root, {'mode':'repository', 'language':'python'})
        self.index = SourceIndex(self.root)
        self.group = analyze_and_index_group(self.index, {'scope':scope['scope'], 'selection_id':scope['selection_id']})
        self.assertEqual(self.group['source_index']['state'], 'indexed')

    def export(self, **options):
        output = io.BytesIO()
        result = export_canonical_group(self.index, self.group['analysis_revision'], output,
            snapshot_id=self.group['analysis_snapshot']['snapshot_id'], **options)
        return result, output.getvalue()

    def test_round_trip_and_tampering(self):
        result, raw = self.export()
        envelope = json.loads(raw)
        self.assertEqual(envelope['snapshot'], {k:v for k,v in self.group.items() if k != 'source_index'})
        self.assertEqual(validate_canonical_export(envelope)['snapshot_id'], self.group['analysis_snapshot']['snapshot_id'])
        self.assertTrue(result['verification']['index_consistent'])
        self.assertEqual(raw, self.export()[1])
        envelope['snapshot']['complete'] = False
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            validate_canonical_export(envelope)

    def test_changed_source_requires_explicit_historical_export(self):
        (self.root / 'a.py').write_text('changed = True\n', encoding='utf-8')
        with self.assertRaises(SourceIndexError):
            self.export()
        result, raw = self.export(allow_historical=True)
        self.assertNotEqual(result['verification']['status']['state'], 'current')
        validate_canonical_export(json.loads(raw))

    def test_wrong_identity_and_flag_rejected(self):
        with self.assertRaises(SourceIndexError):
            export_canonical_group(self.index, self.group['analysis_revision'], io.BytesIO(), snapshot_id='0'*64)
        with self.assertRaises(ValueError):
            self.export(allow_historical=1)


if __name__ == '__main__':
    unittest.main()
