import unittest
from code_analyzer.language_providers.python_syntax import build_python_syntax
from code_analyzer.language_providers.syntax_parity import compare_syntax_contracts, audit_syntax_tree
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect


class ParityTests(unittest.TestCase):
    def test_provider_contracts(self):
        py = "x = 1\n"
        atlas = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
                 " 100002 CALCULATE, 'X' = 1 $\n"
                 " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        a = build_python_syntax(py, relative_path="sample.py")
        b = analyze_source(atlas, config=analysis_config_from_dialect(
            {"profile": "ieee-716-1995"})).hierarchy.to_dict()
        report = compare_syntax_contracts(a, b, left_length=len(py), right_length=len(atlas))
        self.assertTrue(report["contracts_valid"], report)
        self.assertFalse(report["semantic_equivalence_verified"])

    def test_cycle_and_bad_span(self):
        tree = {"schema": "code-analyzer.syntax-tree@1", "root_ids": [],
                "nodes": [{"id": "a", "parent_id": "b", "span": {}},
                          {"id": "b", "parent_id": "a", "span": {}}]}
        codes = {e["code"] for e in audit_syntax_tree(tree, source_length=0)["errors"]}
        self.assertTrue({"parent_cycle", "invalid_span"} <= codes)


if __name__ == "__main__":
    unittest.main()
