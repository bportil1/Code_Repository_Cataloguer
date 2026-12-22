"""Structural lookup candidates, with no lifetime claims."""
import unittest
from code_analyzer.language_providers._atlas_engine.scopes_716_1995 import analyze_scopes


class ScopeTests(unittest.TestCase):
    def test_shadowing_and_unresolved(self):
        ast = {"nodes": [
            {"id": "root", "parent_id": "outer"},
            {"id": "outer", "parent_id": "atlas95-root"},
            {"id": "inner", "parent_id": "outer"},
            {"id": "ref", "parent_id": "inner", "kind": "data_reference_candidate",
             "name": "'X'", "span": {}},
            {"id": "missing", "parent_id": "inner", "kind": "data_reference_candidate",
             "name": "'Y'", "span": {}}]}
        table = {"scopes": [{"id": x} for x in ("atlas95-root", "outer", "inner")],
                 "symbols": [{"id": "a", "scope_id": "outer", "name": "'X'"},
                             {"id": "b", "scope_id": "inner", "name": "'X'"}]}
        result = analyze_scopes(ast, table)
        self.assertEqual(["b"], result["references"][0]["candidate_symbol_ids"])
        self.assertEqual("unresolved", result["references"][1]["status"])
        self.assertEqual("unverified", result["lifetime_status"])


if __name__ == "__main__":
    unittest.main()
