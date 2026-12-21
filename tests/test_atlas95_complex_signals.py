"""Synthetic complex signal structure fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class ComplexSignalTests(unittest.TestCase):
    def test_structure(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DEFINE, 'S', COMPLEX SIGNAL $\n"
               " 100003 SPECIFY, COMPLEX SIGNAL 'S', FREQ 1 HZ $\n"
               " 100004 SPECIFY, COMPLEX FUNCTION, FM $\n"
               " 100005 END, 'S' $\n"
               " 100006 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        ast = data["standard_typed_ast"]
        group = next(n for n in ast["nodes"] if n["kind"] == "complex_signal_structure")
        self.assertTrue(group["fields"]["closed"])
        self.assertFalse(ast["structural_diagnostics"])
        self.assertEqual(4, sum(n["parent_id"] == group["id"] for n in ast["nodes"]))


if __name__ == "__main__":
    unittest.main()
