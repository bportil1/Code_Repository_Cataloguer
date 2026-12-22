"""Synthetic static syntax fixtures for partial §11.3 projection."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class MultipleActionTests(unittest.TestCase):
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

    def test_envelopes_in_control_structure(self):
        nodes = self.parse(["IF, TRUE, THEN", "APPLY, A, B", "REMOVE, ALL",
                            "MEASURE, (A, B), C, D", "MONITOR, (A), B, C",
                            "VERIFY, (A), B, C", "READ, (A, B), C, D",
                            "INITIATE, (A), B, C", "END, IF"])
        kinds = [n["kind"] for n in nodes]
        for action in ("apply", "remove", "measure", "monitor", "verify", "read", "initiate"):
            self.assertIn(action + "_statement_candidate", kinds)
        self.assertEqual(5, kinds.count("measured_fields_candidate"))
        apply = next(n for n in nodes if n["kind"] == "apply_statement_candidate")
        self.assertEqual("then_segment", next(n["kind"] for n in nodes if n["id"] == apply["parent_id"]))

    def test_nested_fields_and_spans(self):
        nodes = self.parse(["MEASURE, (A (B, C), D), E"])
        fields = [n for n in nodes if n["kind"] == "multiple_action_field_candidate"]
        self.assertEqual(3, len(fields))

    def test_malformed_remains_opaque(self):
        nodes = self.parse(["MONITOR, (A, B), C", "VERIFY, (), A", "REMOVE, ALL, A",
                            "MEASURE, (A, B", "READ, (A,), B"])
        self.assertFalse(any(n["kind"].endswith("_statement_candidate") for n in nodes))


if __name__ == "__main__":
    unittest.main()
