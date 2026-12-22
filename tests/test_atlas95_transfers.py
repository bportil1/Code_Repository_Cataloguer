"""Synthetic transfer syntax and source preservation fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class TransferTests(unittest.TestCase):
    def parse(self, lines):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n" +
               "".join(" 100002 " + x + " $\n" for x in lines) +
               " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        return data["standard_typed_ast"]["nodes"]

    def test_transfers_in_nested_body(self):
        nodes = self.parse(["IF, TRUE, THEN", "GO TO, STEP 123456",
                            "PERFORM, 'P' (1, 'X') RESULT ('Y')", "FINISH", "END, IF"])
        kinds = [n["kind"] for n in nodes]
        for kind in ("go_to_statement", "statement_number", "perform_statement",
                     "procedure_reference", "procedure_result", "finish_statement"):
            self.assertIn(kind, kinds)
        go = next(n for n in nodes if n["kind"] == "go_to_statement")
        self.assertEqual("then_segment", next(n["kind"] for n in nodes if n["id"] == go["parent_id"]))

    def test_timed_and_simple_perform(self):
        nodes = self.parse(["PERFORM, TIMED DIGITAL 'P'", "PERFORM, 'Q'"])
        self.assertEqual(2, sum(n["kind"] == "perform_statement" for n in nodes))
        self.assertTrue(any(n["kind"] == "procedure_modifier" for n in nodes))

    def test_unsupported_shapes_remain_opaque(self):
        nodes = self.parse(["GO TO, STEP 123", "FINISH, 'X'", "PERFORM, 'P' RESULT ()"])
        self.assertFalse(any(n["kind"] in ("go_to_statement", "finish_statement",
                                          "perform_statement") for n in nodes))


if __name__ == "__main__":
    unittest.main()
