"""Synthetic timing reference graph fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine.timing_events_716_1995 import build_timing_event_graph


class TimingEventGraphTests(unittest.TestCase):
    def test_named_and_ambiguous_references(self):
        def node(id, kind, parent=None, name=""):
            return dict(id=id, kind=kind, parent_id=parent, name=name, span={})
        ast = {"nodes": [
            node("timer", "timer_name", name="'T'"),
            node("read", "read_timer_statement"),
            node("r", "timer_reference", "read", "'T'"),
            node("reset", "reset_timer_statement"),
            node("s", "timer_reference", "reset", "'X'")]}
        deps = {"references": [
            {"node_id": "r", "candidate_definitions": ["timer"], "status": "unique_candidate"},
            {"node_id": "s", "candidate_definitions": ["a", "b"], "status": "ambiguous"}]}
        graph = build_timing_event_graph(ast, deps)
        self.assertEqual("timer", graph["edges"][0]["target"])
        self.assertEqual("ambiguous", graph["unresolved"][0]["status"])
        self.assertFalse(graph["temporal_order_verified"])


if __name__ == "__main__":
    unittest.main()
