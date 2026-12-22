"""Synthetic source-anchored field-family annotation fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class FieldTests(unittest.TestCase):
    def test_prefix_families_and_spans(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 SETUP, SYNC A, TRANS-ZERO B, MAX-TIME C, UNKNOWN D $\n"
               " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        nodes = data["standard_typed_ast"]["nodes"]
        families = [n for n in nodes if n["status"] == "candidate_family"]
        self.assertEqual({"sync_subfield", "digital_subfield", "max_time_field"},
                         {n["kind"] for n in families})
        for n in families:
            span = n["span"]
            self.assertTrue(src[span["start"]["offset"]:span["end"]["offset"]].startswith(n["name"]))
            self.assertTrue(any(p["id"] == n["parent_id"] for p in nodes))


if __name__ == "__main__":
    unittest.main()
