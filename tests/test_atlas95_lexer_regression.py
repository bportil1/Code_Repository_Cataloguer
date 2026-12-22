"""Source-preserving 1995 scanner regressions, including malformed input."""
import random
import re
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import build_cst, cst_to_source
from code_analyzer.language_providers._atlas_engine.comment_view_716_1995 import comment_records


def position(source, offset):
    lines = re.split(r'\r\n|\r|\n', source[:offset])
    return offset, len(lines), len(lines[-1]) + 1


class LexerRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({'profile':'ieee-716-1995'})

    def scan(self, source):
        result = lex_source(source, config=self.cfg.lexer)
        cursor = 0
        for token in result.tokens:
            start, end = token.span.start, token.span.end
            self.assertEqual((start.offset, start.line, start.column), position(source, cursor))
            self.assertEqual(token.lexeme, source[start.offset:end.offset])
            self.assertEqual((end.offset, end.line, end.column), position(source, end.offset))
            if token.kind.value != 'eof':
                self.assertGreater(end.offset, start.offset)
            cursor = end.offset
        self.assertEqual(cursor, len(source))
        self.assertEqual(result.tokens[-1].kind.value, 'eof')
        for issue in result.diagnostics:
            self.assertTrue(0 <= issue.span.start.offset <= issue.span.end.offset <= len(source))
        return result

    def test_multiline_comment_and_branch_spans(self):
        source = "C words with 'quotes'\r\nand punctuation, $\r\nB branch note $\r\n 100001 FINISH $\r\n"
        result = self.scan(source)
        comments = [t.lexeme for t in result.tokens if t.kind.value == 'comment']
        self.assertEqual(comments, ["C words with 'quotes'\r\nand punctuation, $", ' branch note $'])
        parsed = parse_tokens(result, config=self.cfg.parser)
        cst = build_cst(parsed)
        self.assertEqual(cst_to_source(cst), source)
        records = comment_records(cst, source)['records']
        self.assertEqual([r['kind'] for r in records], ['comment','branch'])
        self.assertEqual(records[1]['text'], 'B branch note $')
        self.assertIsNotNone(records[1]['following_statement_id'])

    def test_first_dollar_ends_comment_even_inside_quote(self):
        result = self.scan("C text 'first $ remainder $\nC next $\n")
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == 'comment'], ["C text 'first $", "C next $"])
        self.assertEqual(''.join(t.lexeme for t in result.tokens if t.kind.value == 'unknown'), 'remainder')

    def test_flag_at_eof_reports_diagnostic(self):
        for source in ('B', 'C', 'B unfinished\nmore', 'C unfinished\nmore'):
            with self.subTest(source=source):
                result = self.scan(source)
                issues = [d for d in result.diagnostics if d.code == 'IEEE1995_UNTERMINATED_COMMENTARY']
                self.assertEqual(len(issues), 1)
                self.assertEqual((issues[0].span.start.offset, issues[0].span.end.offset), (0,len(source)))

    def test_column_and_statement_boundaries(self):
        result = self.scan(" C indented $\nC comment $\n 100001 CALCULATE, C $\nC final $")
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == 'comment'], ['C comment $','C final $'])
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == 'identifier'].count('C'), 2)

    def test_literal_recovery_at_dollar_and_newline(self):
        for source in (" 100001 CALCULATE, 'unfinished $\n 100002 FINISH $",
                       " 100001 CALCULATE, C'unfinished\r\n 100002 FINISH $"):
            with self.subTest(source=source):
                result = self.scan(source)
                self.assertTrue(any(d.code.startswith('IEEE1995_UNTERMINATED') for d in result.diagnostics))
                self.assertIn('FINISH', [t.lexeme for t in result.tokens])

    def test_digital_literals_and_invalid_digits(self):
        result = self.scan(" 100001 CALCULATE, B'101', O'78', X'AF' $")
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == 'number'], ["100001", "B'101'", "O'78'", "X'AF'"])
        self.assertEqual([d.code for d in result.diagnostics].count('IEEE1995_INVALID_DIGITAL_NUMBER'), 1)

    def test_deterministic_malformed_roundtrip(self):
        rng = random.Random(7161995)
        fragments = ['C','B','E',' $','\n','\r\n','\r',' ', "'","C'","B'","X'","'A'",'123','AB','(',')',',','+','é']
        for _ in range(250):
            source = ''.join(rng.choice(fragments) for _ in range(rng.randrange(1,35)))
            with self.subTest(source=source):
                self.scan(source)


if __name__ == '__main__':
    unittest.main()
