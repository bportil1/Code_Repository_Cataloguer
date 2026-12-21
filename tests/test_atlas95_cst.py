"""Synthetic CST regression; no claims of full IEEE 716-1995 conformance."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import build_cst, cst_to_source


class ConcreteSyntaxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})

    def make(self, source):
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        return build_cst(parsed)

    def test_roundtrip_mixed_lines_comments_and_groups(self):
        src = ("C A multi word comment $\r\n"
               " 100001 BEGIN, ATLAS PROGRAM $\r\n"
               " 100002 CALCULATE, (1, 2), C'HELLO WORLD' $\n"
               "B Branch destination commentary $\n"
               " 100003 FINISH $\n  ")
        cst = self.make(src)
        self.assertEqual(src, cst_to_source(cst))
        self.assertTrue(cst['source_roundtrip_complete'])
        self.assertEqual('comment_statement', cst['children'][0]['kind'])
        self.assertIn('branch_comment_statement', [s['kind'] for s in cst['children']])

    def test_groups_keep_nested_commas(self):
        tree = self.make(" 100001 CALCULATE, (1, 2), C'HI' $")
        row = tree['children'][0]
        self.assertEqual(2, sum(c['kind'] == 'field_separator' for c in row['children']))
        groups = [x for seg in row['children'] for x in seg.get('children', []) if x['kind'] == 'delimiter_group']
        self.assertEqual(1, len(groups))
        self.assertIn(',', cst_to_source(groups[0]))

    def test_incomplete_statement_preserved(self):
        src = " 100001 BEGIN, ATLAS MODULE 'X'"
        tree = self.make(src)
        self.assertEqual(src, cst_to_source(tree))
        self.assertFalse(tree['children'][0]['terminated'])

    def test_empty_source_and_trivia(self):
        for src in ('', ' \r\n \t'):
            with self.subTest(src=src):
                self.assertEqual(src, cst_to_source(self.make(src)))

    def test_header_is_annotation_not_duplicated_text(self):
        src = " 100001 FINISH $"
        stmt = self.make(src)['children'][0]
        self.assertEqual('100001', stmt['fixed_fields']['statement_number'])
        self.assertEqual(src, cst_to_source(stmt))

    def test_edition_isolation(self):
        from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
        from code_analyzer.language_providers._atlas_engine.standard_716_1995 import IEEE1995Backend
        backend = require_standard_profile('ieee-716-1995').backend
        self.assertIsInstance(backend, IEEE1995Backend)
        parsed = parse_tokens(lex_source(' 100001 FINISH $', config=self.cfg.lexer), config=self.cfg.parser)
        details, problems = backend.details(parsed, 'ieee-716-1995')
        self.assertIn('standard_concrete_syntax', details)
        self.assertFalse(problems)


if __name__ == '__main__':
    unittest.main()
