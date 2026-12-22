"""Synthetic declared-type and literal-bound fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class TypeTests(unittest.TestCase):
    def test_array_bounds(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DECLARE, VARIABLE, 'A' IS ARRAY (5 THRU 1) OF INTEGER $\n"
               " 100003 FINISH $\n"
               " 100004 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        report = data["standard_type_analysis"]
        self.assertEqual("array_type", report["declarations"][0]["type"]["kind"])
        self.assertEqual(["reversed_array_bounds"], [d["code"] for d in report["diagnostics"]])
        self.assertFalse(report["type_compatibility_verified"])


if __name__ == "__main__":
    unittest.main()
