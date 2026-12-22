"""Synthetic CALCULATE syntax and precedence tests."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile


class ExpressionTests(unittest.TestCase):
    def parse(self, body):
        cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        source = " 100001 " + body + " $"
        parsed = parse_tokens(lex_source(source, config=cfg.lexer), config=cfg.parser)
        data, errors = require_standard_profile("ieee-716-1995").backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        return data["standard_typed_ast"]["nodes"], source

    def test_precedence_and_multiple_assignments(self):
        nodes, src = self.parse("CALCULATE, 'X' = 1 + 2 * 3, 'Y' = ABS(-4)")
        self.assertEqual(2, sum(n["kind"] == "assignment" for n in nodes))
        ops = [n["fields"]["operator"] for n in nodes if n["kind"] == "binary_expression"]
        self.assertEqual(["+", "*"], ops)
        self.assertTrue(any(n["kind"] == "function_candidate" for n in nodes))
        for n in nodes:
            a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
            self.assertTrue(0 <= a <= b <= len(src))

    def test_index_and_group(self):
        nodes, _ = self.parse("CALCULATE, 'A'(1) = (2 + 3) ** 2")
        kinds = {n["kind"] for n in nodes}
        self.assertTrue({"index_selector", "group_expression", "binary_expression"} <= kinds)

    def test_incomplete_expression(self):
        nodes, _ = self.parse("CALCULATE, 'X' = 1 +")
        self.assertFalse(any(n["kind"] == "calculate_statement" for n in nodes))


if __name__ == "__main__":
    unittest.main()
