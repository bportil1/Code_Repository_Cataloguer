"""Preserve CST field association and coordinates across larger source streams."""
import random
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import build_cst, cst_to_source
from code_analyzer.language_providers._atlas_engine.statement_716_1995 import inspect_fields


class CSTScalabilityTests(unittest.TestCase):
    def test_source_ordered_field_association(self):
        cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})
        rng = random.Random(66)
        parts = [" 100001 FINISH $\n", "C note with words $\r\n",
                 "B branch $\n 100002 FINISH $\n", " 100003 CALCULATE, 'X' = 1 $\n",
                 " 100004 CALCULATE, (1 + 2) $\n", "\n"]
        source = ''.join(rng.choice(parts) for _ in range(400))
        lexed = lex_source(source, config=cfg.lexer)
        parsed = parse_tokens(lexed, config=cfg.parser)
        tree = build_cst(parsed)
        self.assertEqual(cst_to_source(tree), source)
        # Compare against the original exhaustive association rule.
        records = list(inspect_fields(source, lexed)[0])
        for stmt, rendered in zip(parsed.statements, tree['children']):
            relevant = next((r for r in records if r.span.start.offset >= stmt.span.start.offset
                             and r.span.end.offset <= stmt.span.end.offset), None)
            if relevant is None:
                self.assertNotIn('fixed_fields', rendered)
                continue
            records.remove(relevant)
            self.assertEqual(rendered['fixed_fields'], {
                'flag':relevant.flag, 'statement_number':relevant.statement_number,
                'number_form':relevant.number_form, 'verb_candidate':relevant.verb,
                'recognition':'lexical_only'})


if __name__ == '__main__':
    unittest.main()
