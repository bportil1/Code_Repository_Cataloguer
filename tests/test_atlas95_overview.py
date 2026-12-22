import unittest
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect


class OverviewTests(unittest.TestCase):
    def test_nested_structure(self):
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 IF, TRUE, THEN $\n"
               " 100003 FINISH $\n"
               " 100004 END, IF $\n"
               " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        data = analyze_source(src, config=analysis_config_from_dialect(
            {"profile": "ieee-716-1995"})).standard_evidence()["standard_program_overview"]
        nodes = {n["id"]: n for n in data["nodes"]}
        group = next(n for n in nodes.values() if n["kind"] == "if_then_else_structure")
        self.assertIn(group["parent_id"], nodes)
        self.assertTrue(group["children"])
        self.assertTrue(all(n["parent_id"] in nodes for n in nodes.values() if n["parent_id"]))


if __name__ == "__main__":
    unittest.main()
