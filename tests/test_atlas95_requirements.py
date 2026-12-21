"""Synthetic INCLUDE/REQUIRE subset and source projection tests."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class RequirementTests(unittest.TestCase):
    def parse(self, lines):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\r\n" +
               "".join(" 100002 " + x + " $\r\n" for x in lines) +
               " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        backend = require_standard_profile("ieee-716-1995").backend
        data, errors = backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        return data["standard_typed_ast"], data["standard_formal_grammar"]

    def test_include_and_require_nodes(self):
        ast, _ = self.parse(["INCLUDE, ATLAS MODULE 'M', 'N'",
                             "INCLUDE, NON-ATLAS MODULE 'EXT'",
                             "REQUIRE, GLOBAL, 'R', SOURCE, DC SIGNAL",
                             "REQUIRE, 'S', SENSOR (VOLTAGE), DC SIGNAL"])
        kinds = [n["kind"] for n in ast["nodes"]]
        self.assertEqual(2, kinds.count("include_statement"))
        self.assertEqual(3, kinds.count("module_name"))
        self.assertEqual(2, kinds.count("require_statement"))
        self.assertIn("characteristic_candidate", kinds)
        self.assertIn("noun_candidate", kinds)

    def test_complex_fields_remain_opaque(self):
        ast, grammar = self.parse(["REQUIRE, 'R', SOURCE, DC SIGNAL, CONTROL, VOLTAGE RANGE 1V TO 2V",
                                  "INCLUDE, ATLAS MODULE"])
        self.assertFalse(any(n["kind"] in ("include_statement", "require_statement") for n in ast["nodes"]))
        self.assertFalse(any("requirement_tree" in r for r in grammar["statements"]))


if __name__ == "__main__":
    unittest.main()
