"""Synthetic static timing syntax fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class TimingTests(unittest.TestCase):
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

    def test_timer_shapes(self):
        ast = self.parse(["READ, (TIME INTO 'X'), TIMER 'T'", "RESET, TIMER ALL",
                          "RESET, DIGITAL TIMER 'T'", "WAIT FOR, 1"])
        kinds = [n["kind"] for n in ast["nodes"]]
        for kind in ("read_timer_statement", "reset_timer_statement", "all_timers",
                     "wait_for_statement"):
            self.assertIn(kind, kinds)

    def test_nested_do(self):
        ast = self.parse(["IF, TRUE, THEN", "DO, SIMULTANEOUS", "DO, TIMED DIGITAL, A",
                          "END, DO", "END, DO", "END, IF"])
        nodes = ast["nodes"]
        groups = [n for n in nodes if n["kind"] in
                  ("do_simultaneous_structure", "do_timed_digital_structure")]
        self.assertEqual(2, len(groups))
        self.assertTrue(all(n["fields"]["closed"] for n in groups))
        self.assertEqual(groups[0]["id"], groups[1]["parent_id"])
        self.assertFalse(ast["structural_diagnostics"])

    def test_recovery(self):
        ast = self.parse(["FINISH", "END, DO", "DO, SIMULTANEOUS"])
        codes = {d["code"] for d in ast["structural_diagnostics"]}
        self.assertTrue({"unmatched_end_do", "unclosed_do"} <= codes)


if __name__ == "__main__":
    unittest.main()
