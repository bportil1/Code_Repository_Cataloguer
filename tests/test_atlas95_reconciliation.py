"""Formal inventory reconciliation remains conservative."""
import unittest
from code_analyzer.language_providers._atlas_engine.reconciliation_716_1995 import reconcile_grammar


class ReconciliationTests(unittest.TestCase):
    def test_observations_never_promote_conformance(self):
        report = reconcile_grammar({"statements": [
            {"statement_id": "s1", "production": "declare-statement", "status": "partial"},
            {"statement_id": "s2", "production": "unknown-shape", "status": "candidate"},
            {"statement_id": "s3", "status": "pending"}]})
        self.assertEqual(1, report["summary"]["partial_observed"])
        self.assertEqual(0, report["summary"]["verified"])
        self.assertEqual(1, len(report["unmatched_observations"]))
        self.assertFalse(report["grammar_conformance_verified"])
        self.assertTrue(all(not r["production_conformance_verified"] for r in report["rules"]))

    def test_empty_source(self):
        report = reconcile_grammar({"statements": []})
        self.assertEqual(report["summary"]["total"], report["summary"]["unobserved"])


if __name__ == "__main__":
    unittest.main()
