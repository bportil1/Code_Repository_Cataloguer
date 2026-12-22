"""Release status must preserve failures and pending external acceptance."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from scripts.atlas95_release_check import command_check, release_status


class ReleaseCheckTests(unittest.TestCase):
    def test_failure_blocks_release(self):
        self.assertEqual(release_status([{'status': 'passed'}, {'status': 'failed'}]), 'blocked')

    def test_local_checks_do_not_certify_live_acceptance(self):
        self.assertEqual(release_status([{'status': 'passed'}, {'status': 'unavailable'}]),
                         'local_checks_passed_pending_live_acceptance')

    def test_empty_unittest_run_is_failure(self):
        result = SimpleNamespace(returncode=0, stdout='', stderr='Ran 0 tests in 0.000s\nOK')
        with patch('scripts.atlas95_release_check.subprocess.run', return_value=result):
            self.assertEqual(command_check('python_unittest', ['python'])['status'], 'failed')

    def test_skips_are_reported(self):
        result = SimpleNamespace(returncode=0, stdout='', stderr='Ran 12 tests in 0.1s\nOK (skipped=2)')
        with patch('scripts.atlas95_release_check.subprocess.run', return_value=result):
            check = command_check('python_unittest', ['python'])
        self.assertEqual(check['tests_run'], 12)
        self.assertEqual(check['skipped'], 2)


if __name__ == '__main__':
    unittest.main()
