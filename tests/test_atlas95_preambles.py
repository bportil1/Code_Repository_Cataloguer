"""Synthetic §6 preamble grouping and flagged-comment boundary regressions."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class PreambleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        cls.backend = require_standard_profile("ieee-716-1995").backend

    def parse(self, source):
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        detail, errors = self.backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(source, cst_to_source(detail["standard_concrete_syntax"]))
        return detail["standard_typed_ast"], detail

    @staticmethod
    def line(body):
        return " 100001 " + body + " $\n"

    def test_program_group_and_procedural_boundary(self):
        s = (self.line("BEGIN, ATLAS PROGRAM 'P'") + self.line("INCLUDE, ATLAS MODULE 'M'")
             + self.line("EXTEND, ATLAS NOUN") + self.line("REQUIRE, SOURCE")
             + self.line("ESTABLISH, BUS PROTOCOL") + self.line("DECLARE, VARIABLE X")
             + self.line("CALCULATE, X") + self.line("TERMINATE, ATLAS PROGRAM 'P'"))
        ast, _ = self.parse(s)
        pre = next(n for n in ast["nodes"] if n["kind"] == "program_preamble_structure")
        children = [n for n in ast["nodes"] if n["parent_id"] == pre["id"]]
        self.assertEqual(["INCLUDE", "EXTEND", "REQUIRE", "ESTABLISH", "DECLARE"],
                         [n["name"] for n in children])
        for n in ast["nodes"]:
            if n["kind"] == "keyword":
                a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
                self.assertEqual(n["name"], s[a:b])
        self.assertFalse(ast["structural_diagnostics"])

    def test_module_empty_and_no_include(self):
        s = self.line("BEGIN, ATLAS MODULE 'M'") + self.line("TERMINATE, ATLAS MODULE 'M'")
        ast, _ = self.parse(s)
        self.assertEqual(1, sum(n["kind"] == "module_preamble_structure" for n in ast["nodes"]))
        s = self.line("BEGIN, ATLAS MODULE 'M'") + self.line("INCLUDE, ATLAS MODULE 'X'")
        ast, _ = self.parse(s)
        self.assertIn("include_in_module_preamble", [d["code"] for d in ast["structural_diagnostics"]])

    def test_optional_program_preamble_and_order_warning(self):
        ast, _ = self.parse(self.line("BEGIN, ATLAS PROGRAM") + self.line("FINISH")
                            + self.line("TERMINATE, ATLAS PROGRAM"))
        self.assertFalse(any(n["kind"] == "program_preamble_structure" for n in ast["nodes"]))
        ast, _ = self.parse(self.line("BEGIN, ATLAS PROGRAM") + self.line("DECLARE, VARIABLE X")
                            + self.line("INCLUDE, ATLAS MODULE 'M'") + self.line("TERMINATE, ATLAS PROGRAM"))
        self.assertIn("preamble_order_candidate", [d["code"] for d in ast["structural_diagnostics"]])

    def test_define_does_not_classify_body_as_preamble(self):
        ast, _ = self.parse(self.line("BEGIN, ATLAS PROGRAM") + self.line("DEFINE, PROCEDURE")
                            + self.line("DECLARE, VARIABLE X") + self.line("END, PROCEDURE")
                            + self.line("TERMINATE, ATLAS PROGRAM"))
        pre = next(n for n in ast["nodes"] if n["kind"] == "program_preamble_structure")
        self.assertTrue(pre["fields"]["continuation_pending"])
        self.assertEqual(["DEFINE"], [n["name"] for n in ast["nodes"] if n["parent_id"] == pre["id"]])

    def test_comments_after_terminators_and_blank_lines(self):
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                s = (" 100001 BEGIN, ATLAS PROGRAM 'P' $" + newline
                     + "C words across lines" + newline + "more words $" + newline
                     + "B branch destination $" + newline + newline
                     + " 100002 DECLARE, VARIABLE X $" + newline
                     + "C end note $" + newline + " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
                ast, detail = self.parse(s)
                self.assertEqual(1, ast["summary"]["paired_units"])
                self.assertEqual(2, sum(n["kind"] == "program_boundary" for n in ast["nodes"]))
                kinds = [n["kind"] for n in detail["standard_concrete_syntax"]["children"]]
                self.assertEqual(2, kinds.count("comment_statement"))
                self.assertEqual(1, kinds.count("branch_comment_statement"))
                self.assertTrue(any(n["kind"] == "program_preamble_structure" for n in ast["nodes"]))


if __name__ == "__main__":
    unittest.main()
