import unittest
from code_analyzer.language_providers._atlas_engine.subtree_716_1995 import extract_subtree


class SubtreeTests(unittest.TestCase):
    def test_extract_and_preserve_source(self):
        span = {"start": {"offset": 1}, "end": {"offset": 4}}
        ast = {"nodes": [{"id": "a", "parent_id": None, "span": span},
                         {"id": "b", "parent_id": "a", "span": span},
                         {"id": "c", "parent_id": "b", "span": span}]}
        result = extract_subtree(ast, "b", source="abcde")
        self.assertEqual(["b", "c"], [n["id"] for n in result["nodes"]])
        self.assertIsNone(result["nodes"][0]["parent_id"])
        self.assertEqual("a", result["original_parent_id"])
        self.assertEqual("bcd", result["source_text"])
        self.assertEqual("a", ast["nodes"][1]["parent_id"])

    def test_unknown_root(self):
        with self.assertRaises(ValueError):
            extract_subtree({"nodes": []}, "missing")


if __name__ == "__main__":
    unittest.main()
