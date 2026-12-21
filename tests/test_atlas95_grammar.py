"""Original synthetic tests: IEEE 716-1995 §18.6.2, formal lines 34–52."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.grammar_716_1995 import (
    Alternatives, OptionalPart, Sequence, Terminal, _match, inspect_grammar,
)
from code_analyzer.language_providers._atlas_engine.tokens import TokenKind


class FormalGrammarInfrastructureTests(unittest.TestCase):
    def setUp(self):
        self.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})

    def grammar(self, source):
        tokens = lex_source(source, config=self.cfg.lexer)
        parsed = parse_tokens(tokens, config=self.cfg.parser)
        return inspect_grammar(parsed)

    def test_four_registered_shapes(self):
        text = (" 100001 BEGIN, ATLAS PROGRAM $\n"
                " 100002 TERMINATE, ATLAS PROGRAM $\n"
                " 100003 BEGIN, ATLAS MODULE 'MOD' $\n"
                " 100004 TERMINATE, ATLAS MODULE 'MOD' $")
        result = self.grammar(text)
        self.assertEqual(4, len(result['registered_productions']))
        self.assertEqual(4, len(result['statements']))
        self.assertTrue(all(x['status'] == 'boundary_shape_recognized_not_conformance'
                            for x in result['statements']))
        self.assertEqual("'MOD'", result['statements'][2]['captures']['name']['lexeme'])

    def test_unknown_statement_remains_pending(self):
        result = self.grammar(" 100001 MEASURE, VOLTAGE $")
        self.assertEqual('production_pending', result['statements'][0]['status'])

    def test_no_prefix_match_for_bad_trailing_tokens(self):
        result = self.grammar(" 100001 BEGIN, ATLAS PROGRAM OTHER EXTRA $")
        self.assertEqual('unrecognized_boundary_shape', result['statements'][0]['status'])

    def test_module_requires_name(self):
        result = self.grammar(" 100001 BEGIN, ATLAS MODULE $")
        self.assertEqual('unrecognized_boundary_shape', result['statements'][0]['status'])

    def test_comments_not_promoted_to_syntax(self):
        result = self.grammar("C THIS IS COMMENTARY $\n 100001 FINISH $")
        self.assertFalse(any(x['status'].startswith('boundary_shape') for x in result['statements']))

    def test_optional_alternatives_and_exact_matching(self):
        tokens = lex_source(" 100001 BEGIN, ATLAS PROGRAM $", config=self.cfg.lexer).tokens
        first = tuple(t for t in tokens if t.kind == TokenKind.IDENTIFIER and t.lexeme == "BEGIN")
        grammar = Sequence((Alternatives((Terminal('NO'), Terminal('BEGIN'))),
                            OptionalPart(Terminal('EXTRA'))))
        result = _match(grammar, first, 0)
        self.assertIsNotNone(result)
        self.assertEqual(1, result.end)

    def test_edition_isolated_metadata(self):
        from code_analyzer.language_providers._atlas_engine.standard_profiles import (
            require_standard_profile, IEEE_716_1995, IEEE_716_1989,
        )
        recent = require_standard_profile(IEEE_716_1995)
        old = require_standard_profile(IEEE_716_1989)
        self.assertNotEqual(type(recent.backend), type(old.backend))
        self.assertIn('not_conformance', recent.metadata()['status'])


if __name__ == '__main__':
    unittest.main()
