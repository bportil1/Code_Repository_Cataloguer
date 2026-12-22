import unittest
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect
from code_analyzer.semantic_graph_presentation import semantic_graph_views


class SemanticViewTests(unittest.TestCase):
    def test_data_view_endpoints(self):
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 CALCULATE, 'A' = 1 $\n"
               " 100003 CALCULATE, 'B' = 'A' + 2 $\n"
               " 100004 TERMINATE, ATLAS PROGRAM 'P' $")
        artifact = analyze_source(src, config=analysis_config_from_dialect(
            {"profile": "ieee-716-1995"})).standard_evidence()
        views = semantic_graph_views(artifact, relative_path="p.as", source_revision="r")
        self.assertEqual(1, len(views["data"]["edges"]))
        for view in views.values():
            ids = {n["id"] for n in view["nodes"]}
            self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in view["edges"]))
            self.assertEqual("r", view["source_revision"])
            self.assertTrue(all(not e["traceable"] for e in view["edges"]))


if __name__ == "__main__":
    unittest.main()
