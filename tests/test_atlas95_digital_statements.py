"""Synthetic §11.4 static syntax envelope fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class DigitalStatementTests(unittest.TestCase):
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

    def test_nested_envelopes(self):
        nodes = self.parse(["IF, TRUE, THEN", "STIMULATE, A, ON B",
                            "SENSE, WHEN A, SENSE-WINDOW B, (C, D), ON E",
                            "PROVE, (A) B C, ON D", "END, IF"])
        kinds = [n["kind"] for n in nodes]
        for action in ("stimulate", "sense", "prove"):
            self.assertIn(action + "_statement_candidate", kinds)
        self.assertEqual(3, kinds.count("on_field_candidate"))
        sense = next(n for n in nodes if n["kind"] == "sense_statement_candidate")
        self.assertEqual("then_segment", next(n["kind"] for n in nodes if n["id"] == sense["parent_id"]))

    def test_malformed_envelopes(self):
        nodes = self.parse(["SENSE, (A, ON B", "STIMULATE, A, ON",
                            "PROVE, A ON B", "SENSE, ON B"])
        self.assertFalse(any(n["kind"] in ("sense_statement_candidate", "stimulate_statement_candidate",
                                          "prove_statement_candidate") for n in nodes))


if __name__ == "__main__":
    unittest.main()
