"""Synthetic iteration and mixed control structure fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class IterationTests(unittest.TestCase):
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

    def test_mixed_nesting(self):
        ast = self.parse(["WHILE, 'X' GT 0, THEN", "IF, TRUE, THEN",
                          "FOR, 'I' = 1 THRU 5, BY 2, THEN", "LEAVE, FOR STEP 20",
                          "END, FOR", "ELSE", "LEAVE, IF", "END, IF", "END, WHILE"])
        nodes = ast["nodes"]
        by_id = {n["id"]: n for n in nodes}
        groups = [n for n in nodes if n["kind"] in
                  ("while_then_structure", "for_then_structure", "if_then_else_structure")]
        self.assertEqual(3, len(groups))
        self.assertTrue(all(n["fields"]["closed"] for n in groups))
        self.assertEqual("iteration_segment", by_id[groups[1]["parent_id"]]["kind"])
        self.assertEqual("then_segment", by_id[groups[2]["parent_id"]]["kind"])
        self.assertTrue(any(n["kind"] == "leave_for_statement" for n in nodes))
        self.assertFalse(ast["structural_diagnostics"])

    def test_recovery(self):
        ast = self.parse(["FOR, 'I' = 1 THRU 3, THEN", "END, WHILE"])
        codes = {d["code"] for d in ast["structural_diagnostics"]}
        self.assertTrue({"unmatched_iteration_boundary", "unclosed_for"} <= codes)

    def test_optional_increment_and_message(self):
        ast = self.parse(["FOR, 'I' = 1 THRU 3, THEN", "END, FOR, 'DONE'"])
        self.assertFalse(ast["structural_diagnostics"])
        self.assertTrue(any(n["kind"] == "message_literal" for n in ast["nodes"]))


if __name__ == "__main__":
    unittest.main()
