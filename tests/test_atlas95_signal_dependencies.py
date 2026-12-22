"""Synthetic named-reference graph fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine.signal_dependencies_716_1995 import build_signal_dependencies


class DependencyTests(unittest.TestCase):
    def test_unit_isolation_and_ambiguity(self):
        def node(id, kind, parent=None, name=""):
            return dict(id=id, kind=kind, parent_id=parent, name=name, span={})
        ast = {"nodes": [
            node("u", "program_structure"), node("v", "module_structure"),
            node("d", "identify_event_statement", "u"),
            node("e1", "event_name", "d", "'E'"),
            node("e2", "event_name", "d", "'E'"),
            node("r", "event_reference", "u", "'E'"),
            node("s", "event_reference", "v", "'E'")]}
        graph = build_signal_dependencies(ast)
        self.assertEqual(["ambiguous", "unresolved"], [r["status"] for r in graph["references"]])
        self.assertFalse(graph["edges"])
        self.assertFalse(graph["semantic_linkage_verified"])


if __name__ == "__main__":
    unittest.main()
