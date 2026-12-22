"""Synthetic explicitly supplied cross-source artifacts."""
import unittest
from code_analyzer.language_providers._atlas_engine.cross_file_716_1995 import resolve_cross_file


def source(attribute=None, reference=False):
    nodes = [{"id": "decl", "kind": "declare_statement", "fields": {"attribute": attribute}},
             {"id": "binding", "parent_id": "decl", "kind": "variable_binding"},
             {"id": "label", "parent_id": "binding", "kind": "declared_label"}]
    return {"standard_typed_ast": {"nodes": nodes},
            "standard_symbol_table": {"symbols": [{"id": "s", "node_id": "label",
                "name": "'X'", "kind": "declared_label"}]},
            "standard_scope_analysis": {"references": [
                {"node_id": "r", "name": "'X'", "status": "unresolved"}] if reference else []}}


class CrossFileTests(unittest.TestCase):
    def test_explicit_exports_and_ambiguity(self):
        result = resolve_cross_file({"a": source("GLOBAL"), "b": source("GLOBAL"),
                                     "local": source(), "consumer": source(reference=True)})
        ref = result["references"][0]
        self.assertEqual("ambiguous", ref["status"])
        self.assertEqual(["a", "b"], [c["source_id"] for c in ref["candidates"]])
        self.assertFalse(result["linkage_verified"])


if __name__ == "__main__":
    unittest.main()
