"""Synthetic I/O syntax fixtures."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class IOTests(unittest.TestCase):
    def parse(self, lines):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        src = "".join(" 100001 " + x + " $\r\n" for x in lines)
        parsed = parse_tokens(lex_source(src, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(src, cst_to_source(data["standard_concrete_syntax"]))
        return data["standard_typed_ast"]["nodes"]

    def test_input_output_and_format(self):
        nodes = self.parse(["INPUT, FROM 'F', INTO 'X', 'Y'(1)",
                            "OUTPUT, TO 'F', C'VALUE', 'X': HEXADECIMAL 8"])
        kinds = [n["kind"] for n in nodes]
        self.assertIn("input_statement", kinds)
        self.assertIn("output_statement", kinds)
        self.assertEqual(2, kinds.count("file_reference"))
        self.assertIn("index_selector", kinds)
        fmt = next(n for n in nodes if n["kind"] == "output_format")
        self.assertEqual("HEXADECIMAL", fmt["fields"]["format"])

    def test_file_access_candidates(self):
        nodes = self.parse(["ENABLE, OUTPUT TO NEW C'FILE', VIA 'F'", "DISABLE, 'F'"])
        kinds = [n["kind"] for n in nodes]
        self.assertIn("enable_file_access_statement", kinds)
        self.assertIn("disable_file_access_statement", kinds)

    def test_incomplete_remains_opaque(self):
        nodes = self.parse(["INPUT, FROM 'F', INTO", "OUTPUT, TO 'F',"])
        self.assertFalse(any(n["kind"] in ("input_statement", "output_statement") for n in nodes))


if __name__ == "__main__":
    unittest.main()
