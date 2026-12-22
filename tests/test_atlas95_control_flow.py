"""Synthetic structural control-flow fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class ControlFlowTests(unittest.TestCase):
    def test_branch_and_jump(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 IF, TRUE, THEN $\n"
               " 100003 GO TO, STEP 100006 $\n"
               " 100004 ELSE $\n"
               " 100005 FINISH $\n"
               " 100007 END, IF $\n"
               " 100006 FINISH $\n"
               " 100008 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        graph = data["standard_control_flow"]["graphs"][0]
        kinds = {e["kind"] for e in graph["edges"]}
        self.assertTrue({"true", "false", "go_to", "finish"} <= kinds)
        ids = {n["id"] for n in graph["nodes"]}
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in graph["edges"]))
        self.assertFalse(data["standard_control_flow"]["execution_semantics_verified"])


if __name__ == "__main__":
    unittest.main()
