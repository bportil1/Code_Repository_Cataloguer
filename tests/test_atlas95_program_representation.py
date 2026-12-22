import unittest
from code_analyzer.language_providers._atlas_engine.program_representation_716_1995 import build_program_representation


class ProgramRepresentationTests(unittest.TestCase):
    def test_source_qualified_ids(self):
        def artifact():
            return {"standard_typed_ast": {"nodes": [
                {"id": "root", "kind": "source_unit", "name": "Root", "span": {}},
                {"id": "n", "parent_id": "root", "kind": "statement", "name": "N", "span": {}}]},
                "standard_symbol_table": {"symbols": []},
                "standard_scope_analysis": {"references": []}}
        graph = build_program_representation({"a:b": artifact(), "a": artifact()})
        self.assertEqual(4, len({n["id"] for n in graph["nodes"]}))
        self.assertEqual(2, len(graph["edges"]))
        self.assertFalse(graph["semantic_linkage_verified"])


if __name__ == "__main__":
    unittest.main()
