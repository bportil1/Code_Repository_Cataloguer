"""Synthetic vocabulary annotation fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class VocabularyTests(unittest.TestCase):
    def test_selected_words_and_quoted_names(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 SETUP, AC SIGNAL, BANDWIDTH 1, 'ALT', UNKNOWN $\n"
               " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        nodes = data["standard_typed_ast"]["nodes"]
        vocab = [n for n in nodes if n["status"] == "candidate_vocabulary"]
        self.assertEqual(["AC SIGNAL", "BANDWIDTH"], [n["name"] for n in vocab])
        for n in vocab:
            span = n["span"]
            self.assertEqual(n["name"], src[span["start"]["offset"]:span["end"]["offset"]])


if __name__ == "__main__":
    unittest.main()
