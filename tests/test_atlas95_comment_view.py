import unittest
from code_analyzer.language_providers._atlas_engine import analyze_source, analysis_config_from_dialect


class CommentViewTests(unittest.TestCase):
    def test_multiline_comments_and_branch(self):
        src = ("C Words stay together\nwith 'quotes' $\n"
               "B Branch comment $\n"
               " 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 TERMINATE, ATLAS PROGRAM 'P' $")
        evidence = analyze_source(src, config=analysis_config_from_dialect(
            {"profile": "ieee-716-1995"})).standard_evidence()
        records = evidence["standard_comment_records"]["records"]
        self.assertEqual(["comment", "branch"], [r["kind"] for r in records])
        self.assertEqual("C Words stay together\nwith 'quotes' $", records[0]["text"])
        self.assertIsNotNone(records[1]["following_statement_id"])
        for record in records:
            span = record["span"]
            self.assertEqual(record["text"], src[span["start"]["offset"]:span["end"]["offset"]])


if __name__ == "__main__":
    unittest.main()
