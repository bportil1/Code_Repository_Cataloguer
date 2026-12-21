"""Synthetic signal field projection tests."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class SignalTests(unittest.TestCase):
    def parse(self, middle):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n" + middle +
               " 100099 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        return data["standard_typed_ast"]

    def test_fields_and_placeholders(self):
        ast = self.parse(" 100002 DEFINE, 'S', SIGNAL, AC SIGNAL, VOLTAGE ( ) V, FREQ ( ) HZ $\n"
                         " 100003 DECLARE, VARIABLE, 'X' IS INTEGER $\n")
        kinds = [n["kind"] for n in ast["nodes"]]
        self.assertEqual(1, kinds.count("define_signal_statement"))
        self.assertEqual(3, kinds.count("signal_field_candidate"))
        self.assertEqual(2, kinds.count("signal_placeholder"))
        pre = next(n for n in ast["nodes"] if n["kind"] == "program_preamble_structure")
        self.assertFalse(pre["fields"]["continuation_pending"])
        self.assertEqual(["define_signal_statement", "declare_statement"],
                         [n["kind"] for n in ast["nodes"] if n["parent_id"] == pre["id"]])

    def test_unbalanced_field_remains_opaque(self):
        ast = self.parse(" 100002 DEFINE, 'S', SIGNAL, VOLTAGE ( $\n")
        self.assertFalse(any(n["kind"] == "define_signal_statement" for n in ast["nodes"]))


if __name__ == "__main__":
    unittest.main()
