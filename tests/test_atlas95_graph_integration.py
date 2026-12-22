import tempfile
import unittest
from pathlib import Path
from code_analyzer.source_analysis import atlas_syntax_response
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect


class GraphIntegrationTests(unittest.TestCase):
    def test_revision_bound_program_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.as"
            path.write_text(" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
                            " 100002 FINISH $\n"
                            " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
            response = atlas_syntax_response("p.as", tmp, analysis_config_from_dialect(
                {"profile": "ieee-716-1995"}))
            view = response["program_graph_view"]
            self.assertEqual(response["ast_graph_view"]["source_revision"], view["source_revision"])
            ids = {n["id"] for n in view["nodes"]}
            self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in view["edges"]))
            self.assertEqual(ids, set(view["source_anchors"]))


if __name__ == "__main__":
    unittest.main()
