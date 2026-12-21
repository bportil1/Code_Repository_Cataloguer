"""Synthetic IDENTIFY subset fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class EventTests(unittest.TestCase):
    def test_identify_families(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        lines = ["IDENTIFY, TIMER 'T' TIME INTERVAL, RANGE 1S TO 2S",
                 "IDENTIFY, EVENT 'E' AS MANUAL-INTERVENTION",
                 "IDENTIFY, EVENT 'F' AS EVERY 2 OCCURRENCES OF 'E'",
                 "IDENTIFY, EVENT 'G' AS TIMER 'T' EQ 1S",
                 "IDENTIFY, EVENT INTERVAL 'I' AS FROM 'E' TO 'F'",
                 "IDENTIFY, EVENT INTERVAL 'J' AS NOT 'I' AND 'K'",
                 "IDENTIFY, EVENT INDICATOR 'Q' AS SET BY 'E'"]
        src = " 100001 BEGIN, ATLAS PROGRAM 'P' $\n" + "".join(
            " 100002 " + x + " $\n" for x in lines) + " 100003 TERMINATE, ATLAS PROGRAM 'P' $"
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        kinds = [n["kind"] for n in data["standard_typed_ast"]["nodes"]]
        self.assertIn("identify_timer_statement", kinds)
        self.assertEqual(3, kinds.count("identify_event_statement"))
        self.assertEqual(2, kinds.count("identify_event_interval_statement"))
        self.assertIn("identify_event_indicator_statement", kinds)
        self.assertIn("time_based_event", kinds)
        self.assertIn("interval_operator", kinds)


if __name__ == "__main__":
    unittest.main()
