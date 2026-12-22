"""Host-neutral acceptance checks without requiring an installed PAH host."""
import unittest
from unittest.mock import patch

from scripts.atlas95_pah_acceptance import run_acceptance


class PAHContractAcceptanceTests(unittest.TestCase):
    def test_missing_web_dependency_is_explicit(self):
        with patch('code_analyzer.integrations.pah.find_spec', return_value=None):
            report = run_acceptance()
            self.assertEqual(report['status'], 'partial')
            self.assertFalse(report['live_pah_verified'])
            self.assertEqual(run_acceptance(require_web=True)['status'], 'failed')

    def test_launch_contract_with_simulated_flask_availability(self):
        with patch('code_analyzer.integrations.pah.find_spec', return_value=object()), \
             patch('scripts.atlas95_pah_acceptance.standalone_acceptance',
                   return_value={'status': 'passed', 'checks': []}):
            report = run_acceptance(require_web=True)
        self.assertEqual(report['status'], 'passed', report['checks'])
        self.assertFalse(report['live_pah_verified'])

    def test_invalid_launch_spec_is_reported(self):
        with patch('code_analyzer.integrations.pah.find_spec', return_value=object()), \
             patch('code_analyzer.integrations.pah.CodeAnalyzerRuntimeAdapter.process_launch_spec',
                   return_value={'command': []}), \
             patch('scripts.atlas95_pah_acceptance.standalone_acceptance',
                   return_value={'status': 'passed', 'checks': []}):
            report = run_acceptance()
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(next(c for c in report['checks'] if c['name'] == 'launch_spec')['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
