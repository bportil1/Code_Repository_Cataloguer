"""Synthetic static databus envelope fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class DatabusTests(unittest.TestCase):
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

    def test_envelopes(self):
        nodes = self.parse(["IF, TRUE, THEN", "DO, EXCHANGE USING 'C', A",
                            "UPDATE, 'P', PROTOCOL USING 'C', A",
                            "FETCH, 'E', EXCHANGE USING 'C'",
                            "ENABLE, EXCHANGE-CONFIGURATION 'C', A",
                            "CONNECT, EXCHANGE-CONFIGURATION 'C', A",
                            "DISCONNECT, EXCHANGE-CONFIGURATION 'C', A",
                            "DISABLE, EXCHANGE-CONFIGURATION 'C'", "END, IF"])
        kinds = [n["kind"] for n in nodes]
        for kind in ("do_exchange_statement_candidate", "update_protocol_statement_candidate",
                     "fetch_exchange_statement_candidate",
                     "enable_exchange_configuration_statement_candidate",
                     "connect_exchange_configuration_statement_candidate",
                     "disconnect_exchange_configuration_statement_candidate",
                     "disable_exchange_configuration_statement_candidate"):
            self.assertIn(kind, kinds)
        do = next(n for n in nodes if n["kind"] == "do_exchange_statement_candidate")
        self.assertEqual("then_segment", next(n["kind"] for n in nodes if n["id"] == do["parent_id"]))

    def test_malformed_and_other_forms(self):
        nodes = self.parse(["DO, EXCHANGE USING", "UPDATE, 'P', PROTOCOL USING",
                            "CONNECT, EXCHANGE-CONFIGURATION (A", "RESET, TIMER ALL"])
        self.assertFalse(any(n["kind"].endswith("_statement_candidate") and
                             "exchange" in n["kind"] for n in nodes))
        self.assertTrue(any(n["kind"] == "reset_timer_statement" for n in nodes))


if __name__ == "__main__":
    unittest.main()
