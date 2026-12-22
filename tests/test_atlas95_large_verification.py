"""Scalable synthetic source verification without external files."""
import unittest

from scripts.atlas95_verify_large import synthetic_program, verify_program


class LargeProgramVerificationTests(unittest.TestCase):
    def test_scaled_programs(self):
        for size in (1, 32, 128):
            with self.subTest(statements=size):
                report = verify_program(size)
                self.assertEqual(report['status'], 'passed', report['checks'])
                self.assertFalse(report['grammar_conformance_verified'])
                self.assertFalse(report['execution_semantics_verified'])

    def test_source_is_deterministic(self):
        self.assertEqual(synthetic_program(12), synthetic_program(12))
        self.assertEqual(synthetic_program(12).count('CALCULATE,'), 12)

    def test_invalid_sizes(self):
        for size in (0, -1, True, 1.5):
            with self.subTest(size=size), self.assertRaises(ValueError):
                synthetic_program(size)


if __name__ == '__main__':
    unittest.main()
