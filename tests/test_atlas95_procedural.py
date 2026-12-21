"""Synthetic procedural containment fixtures (§7)."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class ProceduralTests(unittest.TestCase):
    def test_program_and_procedure_body(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DEFINE, 'F', PROCEDURE $\n"
               " 100003 DECLARE, VARIABLE, 'X' IS INTEGER $\n"
               " 100004 CALCULATE, 'X' = 1 $\n"
               " 100005 LEAVE, 'F' $\n"
               " 100006 END, 'F' $\n"
               " 100007 OUTPUT, 'X' $\n"
               " 100008 FINISH $\n"
               " 100009 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        nodes = data["standard_typed_ast"]["nodes"]
        groups = [n for n in nodes if n["kind"] == "main_procedural_structure"]
        self.assertEqual(2, len(groups))
        families = {n["fields"].get("procedural_family_candidate") for n in nodes}
        self.assertTrue({"data_processing", "control", "input_output"} <= families)
        self.assertTrue(any(n["kind"] == "local_preamble_structure" for n in nodes))
        self.assertFalse(data["standard_typed_ast"]["structural_diagnostics"])


if __name__ == "__main__":
    unittest.main()
