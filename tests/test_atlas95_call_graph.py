"""Synthetic local procedure-call graph fixture."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class CallGraphTests(unittest.TestCase):
    def test_local_and_missing_calls(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 DEFINE, 'PROC', PROCEDURE $\n"
               " 100003 FINISH $\n"
               " 100004 END, 'PROC' $\n"
               " 100005 PERFORM, 'PROC' $\n"
               " 100006 PERFORM, 'MISSING' $\n"
               " 100007 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        graph = data["standard_call_graph"]
        self.assertEqual(["local_candidate", "unresolved"], [c["status"] for c in graph["calls"]])
        self.assertEqual(1, len(graph["edges"]))
        self.assertFalse(graph["linkage_verified"])


if __name__ == "__main__":
    unittest.main()
