"""Synthetic digital configuration structure tests."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class DigitalConfigTests(unittest.TestCase):
    def test_configuration_pairing(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DEFINE, 'C', DIGITAL CONFIGURATION $\n"
               " 100003 DEFINE, 'S', DIGITAL SOURCE, SAME AS 'OLD' $\n"
               " 100004 DEFINE, 'R', DIGITAL SENSOR, CNX J1 $\n"
               " 100005 END, 'C' $\n"
               " 100006 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        ast = data["standard_typed_ast"]
        group = next(n for n in ast["nodes"] if n["kind"] == "digital_configuration_structure")
        self.assertTrue(group["fields"]["closed"])
        self.assertEqual(4, sum(n["parent_id"] == group["id"] for n in ast["nodes"]))
        self.assertFalse(ast["structural_diagnostics"])
        self.assertTrue(any(n["kind"] == "digital_alias" for n in ast["nodes"]))


if __name__ == "__main__":
    unittest.main()
