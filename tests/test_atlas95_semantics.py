"""Synthetic expression-family inference fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine.semantics_716_1995 import validate_expressions


class SemanticTests(unittest.TestCase):
    def test_literal_arithmetic_and_unknown_reference(self):
        ast = {"nodes": [
            {"id": "sum", "kind": "binary_expression", "name": "+", "fields": {"operator": "+"}},
            {"id": "a", "parent_id": "sum", "field": "left", "kind": "numeric_literal", "name": "2"},
            {"id": "b", "parent_id": "sum", "field": "right", "kind": "numeric_literal", "name": "3"},
            {"id": "x", "kind": "data_reference_candidate", "name": "'X'"}]}
        report = validate_expressions(ast)
        families = {e["node_id"]: e["family"] for e in report["expressions"]}
        self.assertEqual("numeric", families["sum"])
        self.assertEqual("unknown", families["x"])
        self.assertFalse(report["semantic_validation_verified"])


if __name__ == "__main__":
    unittest.main()
