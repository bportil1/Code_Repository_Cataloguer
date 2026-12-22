"""Standalone acceptance runs against disposable, original local fixtures."""
import importlib.util
import unittest
from unittest.mock import patch

from scripts.atlas95_standalone_acceptance import run_acceptance


class StandaloneAcceptanceTests(unittest.TestCase):
    def test_core_acceptance(self):
        report = run_acceptance()
        self.assertEqual(report['status'], 'passed', report['checks'])
        statuses = {c['name']: c['status'] for c in report['checks']}
        for name in ('single_file_views', 'python_regression', 'directory_inventory',
                     'canonical_export_and_stale_source'):
            self.assertEqual(statuses[name], 'passed')
        self.assertEqual(statuses['flask_routes'], 'not_requested')
        self.assertFalse(report['browser_acceptance_verified'])
        self.assertFalse(report['pah_integration_verified'])

    def test_failure_is_reported(self):
        with patch('scripts.atlas95_standalone_acceptance.atlas_syntax_response',
                   side_effect=ValueError('fixture failure')):
            report = run_acceptance()
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['checks'][0]['status'], 'failed')
        self.assertIn('fixture failure', report['checks'][0]['error'])

    @unittest.skipUnless(importlib.util.find_spec('flask'), 'Flask web extra not installed')
    def test_flask_routes(self):
        report = run_acceptance(web=True)
        self.assertEqual(report['status'], 'passed', report['checks'])


if __name__ == '__main__':
    unittest.main()
