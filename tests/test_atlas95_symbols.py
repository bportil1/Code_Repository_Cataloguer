"""Synthetic structural symbol inventory fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class SymbolTests(unittest.TestCase):
    def test_declarations_and_duplicates(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DECLARE, VARIABLE, 'A', 'B' IS INTEGER $\n"
               " 100003 DECLARE, VARIABLE, 'A' IS INTEGER $\n"
               " 100004 FINISH $\n"
               " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        table = data["standard_symbol_table"]
        self.assertEqual(["'A'", "'B'", "'A'"], [s["name"] for s in table["symbols"]])
        self.assertEqual(1, len(table["diagnostics"]))
        self.assertFalse(table["reference_resolution_verified"])
        ids = {s["id"] for s in table["scopes"]}
        self.assertTrue(all(s["scope_id"] in ids for s in table["symbols"]))


if __name__ == "__main__":
    unittest.main()
