"""Keep the published coverage summary aligned with local evidence."""
from pathlib import Path
import unittest

from scripts.atlas95_coverage_report import build_report, render_markdown


class CoverageReportTests(unittest.TestCase):
    def test_generated_report_matches(self):
        report = build_report()
        published = Path(__file__).resolve().parents[1] / 'ATLAS95_COVERAGE.md'
        self.assertEqual(published.read_text(encoding='utf-8'), render_markdown(report))
        self.assertEqual(sum(s['inventory'] for s in report['sections'].values()), len(report['rows']))
        self.assertEqual(sum(s['observed'] for s in report['sections'].values()),
                         sum(bool(r['observed_fixture_ids']) for r in report['rows']))
        self.assertFalse(report['grammar_conformance_verified'])
        self.assertTrue(all(not r['production_conformance_verified'] for r in report['rows']))


if __name__ == '__main__':
    unittest.main()
