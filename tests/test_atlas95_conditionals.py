"""Synthetic nested IF structure fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class ConditionalTests(unittest.TestCase):
    def parse(self, lines):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n" +
               "".join(" 100002 " + x + " $\n" for x in lines) +
               " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        return data["standard_typed_ast"]

    def test_nested_branches(self):
        ast = self.parse(["IF, 'X' GT 0, THEN", "IF, TRUE, THEN", "OUTPUT, 'X'",
                          "ELSE", "LEAVE, IF", "END, IF", "ELSE", "FINISH", "END, IF"])
        nodes = ast["nodes"]
        groups = [n for n in nodes if n["kind"] == "if_then_else_structure"]
        self.assertEqual(2, len(groups))
        self.assertTrue(all(n["fields"]["closed"] for n in groups))
        self.assertEqual(2, sum(n["kind"] == "else_segment" for n in nodes))
        self.assertTrue(any(n["kind"] == "leave_if_statement" for n in nodes))
        self.assertFalse(ast["structural_diagnostics"])

    def test_recovery(self):
        ast = self.parse(["IF, TRUE, THEN", "ELSE", "ELSE", "OUTPUT, 1"])
        codes = {d["code"] for d in ast["structural_diagnostics"]}
        self.assertTrue({"duplicate_else", "unclosed_if"} <= codes)


if __name__ == "__main__":
    unittest.main()
