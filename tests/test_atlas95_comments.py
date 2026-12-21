"""ATLAS95-03: original synthetic flag-column commentary and span fixtures.

IEEE 716-1995 §15.3.2.4; no real user files or third-party source embedded.
"""
import unittest

from code_analyzer.language_providers._atlas_engine import (
    analysis_config_from_dialect, analyze_source, lex_source, parse_source,
)
from code_analyzer.language_providers._atlas_engine.standard_profiles import IEEE_716_1995


class FlaggedCommentary1995(unittest.TestCase):
    def setUp(self):
        self.cfg = analysis_config_from_dialect({"profile": IEEE_716_1995})

    def lex(self, text):
        result = lex_source(text, config=self.cfg.lexer)
        self.assertEqual("".join(t.lexeme for t in result.tokens), text)
        self.assertEqual([t.span.start.offset for t in result.tokens[:-1]],
                         [sum(len(p.lexeme) for p in result.tokens[:i]) for i in range(len(result.tokens)-1)])
        self.assertEqual(result.tokens[-1].span.start.offset, len(text))
        return result

    def test_multiline_crlf_comment_is_atomic_and_roundtrip(self):
        src = "C Several words, 'quotation'\r\nnext row, $\r\n 100001 FINISH $\r\n"
        tokens = self.lex(src).tokens
        comments = [t for t in tokens if t.kind.value == "comment"]
        self.assertEqual([c.lexeme for c in comments], ["C Several words, 'quotation'\r\nnext row, $"])
        self.assertEqual((comments[0].span.start.line, comments[0].span.end.line), (1, 2))
        self.assertEqual(comments[0].span.end.column, len("next row, $")+1)
        parsed = parse_source(src, config=self.cfg.parser, lexer_config=self.cfg.lexer)
        self.assertEqual(parsed.to_source(), src)
        self.assertEqual(len(parsed.statements), 2)

    def test_branch_comment_is_distinct_flag_with_preserved_text(self):
        src = "B from alternate branch $\n 123456 FINISH $\n"
        tokens = self.lex(src).tokens
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "flag"], ["B"])
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "comment"], [" from alternate branch $"])
        self.assertEqual([t.kind.value for t in tokens[:2]], ["flag", "comment"])
        self.assertEqual(analyze_source(src, config=self.cfg).to_dict()["summary"]["statement_count"], 2)

    def test_adjacent_comments_and_executable_token_not_comment(self):
        src = "C first $\nC second $\n 100001 CALCULATE, C $\n"
        tokens = self.lex(src).tokens
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "comment"],
                         ["C first $", "C second $"])
        self.assertIn("C", [t.lexeme for t in tokens if t.kind.value == "identifier"])

    def test_column_one_matters_and_no_implicit_flag_at_continuation(self):
        src = " C indented is not a flagged comment $\nC new line after term $\n"
        tokens = self.lex(src).tokens
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "comment"],
                         ["C new line after term $"])
        self.assertEqual(tokens[1].lexeme, "C")

    def test_unterminated_c_and_b_report_full_span_without_splitting(self):
        for flag in "CB":
            with self.subTest(flag=flag):
                src = flag + " commentary with words\nmore text"
                result = self.lex(src)
                self.assertEqual(len(result.diagnostics), 1)
                issue = result.diagnostics[0]
                self.assertEqual(issue.code, "IEEE1995_UNTERMINATED_COMMENTARY")
                self.assertEqual((issue.span.start.offset, issue.span.end.offset), (0, len(src)))
                self.assertEqual(len([t for t in result.tokens if t.kind.value == "comment"]), 1)

    def test_dollar_ends_comment_even_if_preceded_by_quote(self):
        src = "C text with 'quoted $ and remaining content $\n"
        tokens = self.lex(src).tokens
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "comment"],
                         ["C text with 'quoted $"])
        self.assertNotIn("and remaining content", [t.lexeme for t in tokens if t.kind.value == "comment"])
        self.assertIn("$", [t.lexeme for t in tokens if t.kind.value == "punctuation"])

    def test_leading_newlines_and_e_entry_flag_do_not_confuse_comment(self):
        src = "\r\nC note $\r\nE 100001 FINISH $\r\n"
        tokens = self.lex(src).tokens
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "comment"], ["C note $"])
        self.assertEqual([t.lexeme for t in tokens if t.kind.value == "flag"], ["E"])


if __name__ == "__main__":
    unittest.main()
