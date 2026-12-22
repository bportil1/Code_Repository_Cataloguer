"""Synthetic named file-resource relationship fixture."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class ResourceTests(unittest.TestCase):
    def test_named_file_relationships(self):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\n"
               " 100002 ENABLE, OUTPUT TO NEW 'PATH', VIA 'F' $\n"
               " 100003 OUTPUT, TO 'F', 1 $\n"
               " 100004 DISABLE, 'F' $\n"
               " 100005 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        graph = data["standard_resource_graph"]
        self.assertEqual(1, len(graph["resources"]))
        self.assertEqual({"enable", "write", "disable"}, {e["kind"] for e in graph["edges"]})
        self.assertFalse(graph["resource_binding_verified"])


if __name__ == "__main__":
    unittest.main()
