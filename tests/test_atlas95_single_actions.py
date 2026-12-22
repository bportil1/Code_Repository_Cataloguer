"""Synthetic static syntax fixtures for partial §11.2 projection."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class SingleActionTests(unittest.TestCase):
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

    def test_named_references_and_nesting(self):
        nodes = self.parse(["IF, TRUE, THEN", "ENABLE, EVENT 'E1', 'E2'",
                            "DISABLE, EVENT ALL", "ENABLE, COMPLEX SIGNAL 'S'", "END, IF"])
        kinds = [n["kind"] for n in nodes]
        self.assertEqual(2, kinds.count("event_reference"))
        self.assertIn("all_events", kinds)
        self.assertIn("enable_complex_signal_statement", kinds)
        event = next(n for n in nodes if n["kind"] == "enable_event_statement")
        self.assertEqual("then_segment", next(n["kind"] for n in nodes if n["id"] == event["parent_id"]))

    def test_field_envelopes(self):
        nodes = self.parse(["SETUP, A (B, C), D", "FETCH, (A, B), C", "RESET, A, B"])
        kinds = [n["kind"] for n in nodes]
        self.assertIn("setup_statement_candidate", kinds)
        self.assertIn("fetch_statement_candidate", kinds)
        self.assertIn("reset_statement_candidate", kinds)
        self.assertEqual(6, kinds.count("single_action_field_candidate"))

    def test_malformed_and_existing_io(self):
        nodes = self.parse(["ENABLE, EVENT", "DISABLE, EVENT ALL, 'E'",
                            "CHANGE, A (B", "DISABLE, 'FILE'"])
        kinds = [n["kind"] for n in nodes]
        self.assertNotIn("enable_event_statement", kinds)
        self.assertNotIn("disable_event_statement", kinds)
        self.assertIn("disable_file_access_statement", kinds)


if __name__ == "__main__":
    unittest.main()
