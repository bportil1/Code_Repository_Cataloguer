"""Synthetic static databus graph fixture."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class DatabusGraphTests(unittest.TestCase):
    def test_named_configuration(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 ENABLE, EXCHANGE-CONFIGURATION 'C', A $\n"
               " 100003 DO, EXCHANGE USING 'C', B $\n"
               " 100004 DISABLE, EXCHANGE-CONFIGURATION 'C' $\n"
               " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        graph = data["standard_databus_graph"]
        self.assertEqual(1, len(graph["configurations"]))
        self.assertEqual(3, len(graph["edges"]))
        self.assertFalse(graph["protocol_semantics_verified"])


if __name__ == "__main__":
    unittest.main()
