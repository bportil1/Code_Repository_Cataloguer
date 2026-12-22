"""Synthetic reaching-definition fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class DataFlowTests(unittest.TestCase):
    def test_assignment_reaches_use(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 CALCULATE, 'A' = 1 $\n"
               " 100003 CALCULATE, 'B' = 'A' + 2 $\n"
               " 100004 FINISH $\n"
               " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        graph = data["standard_data_flow"]["graphs"][0]
        self.assertEqual(["'A'"], [e["name"] for e in graph["def_use_edges"]])
        self.assertEqual(2, len(graph["definitions"]))
        self.assertFalse(data["standard_data_flow"]["execution_semantics_verified"])


if __name__ == "__main__":
    unittest.main()
