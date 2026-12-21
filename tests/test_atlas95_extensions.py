"""Synthetic extension and protocol envelope tests."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class ExtensionTests(unittest.TestCase):
    def test_envelopes_and_source(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 EXTEND, GLOBAL, ATLAS NOUN 'N', FOR VERBS APPLY, SPEC 'S' $\n"
               " 100003 ESTABLISH, BUS PROTOCOL 'P', SPEC 'S', CNX J1 $\n"
               " 100004 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        nodes = data["standard_typed_ast"]["nodes"]
        self.assertTrue(any(n["kind"] == "extend_statement" for n in nodes))
        self.assertTrue(any(n["kind"] == "establish_protocol_statement" for n in nodes))
        self.assertTrue(any(n["kind"] == "protocol_name" for n in nodes))


if __name__ == "__main__":
    unittest.main()
