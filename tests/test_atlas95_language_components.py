"""1995 lexical components: original, synthetic tests (§§15.2, 15.5, 15.10)."""
import unittest
from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.tokens import TokenKind


class LanguageComponents1995Tests(unittest.TestCase):
    def setUp(self):
        self.config = analysis_config_from_dialect({"profile": "ieee-716-1995"})

    def tokens(self, text):
        result = lex_source(text, config=self.config.lexer)
        self.assertEqual("".join(t.lexeme for t in result.tokens), text)
        return result, [t for t in result.tokens if t.kind not in (
            TokenKind.WHITESPACE, TokenKind.NEWLINE, TokenKind.EOF)]

    def test_digital_literal_atomic(self):
        result, tokens = self.tokens(" 100001 OUTPUT, B'1010', O'71', X'0AF' $")
        self.assertEqual([t.lexeme for t in tokens if t.kind == TokenKind.NUMBER],
                         ["100001", "B'1010'", "O'71'", "X'0AF'"])
        self.assertEqual((), result.diagnostics)

    def test_character_string_and_apostrophe_label_atomic(self):
        result, tokens = self.tokens(" 100001 OUTPUT, C   'HELLO WORLD', 'LABEL WITH BLANKS' $")
        self.assertEqual([t.lexeme for t in tokens if t.kind == TokenKind.STRING],
                         ["C   'HELLO WORLD'", "'LABEL WITH BLANKS'"])
        self.assertEqual((), result.diagnostics)

    def test_bad_digital_digits_reported_without_splitting(self):
        result, tokens = self.tokens(" 100001 OUTPUT, B'102', O'89', X'GG', B'' $")
        self.assertEqual(4, len([t for t in tokens if t.kind == TokenKind.NUMBER and "'" in t.lexeme]))
        self.assertEqual(4, [d.code for d in result.diagnostics].count("IEEE1995_INVALID_DIGITAL_NUMBER"))

    def test_unterminated_literal_does_not_eat_dollar_or_next_statement(self):
        text = " 100001 OUTPUT, X'AB $\n 100002 FINISH $"
        result, tokens = self.tokens(text)
        self.assertIn("IEEE1995_UNTERMINATED_TYPED_LITERAL", [d.code for d in result.diagnostics])
        self.assertIn("FINISH", [t.lexeme for t in tokens])
        self.assertEqual(2, sum(t.lexeme == "$" for t in tokens))

    def test_numeric_literals_and_operator_separation(self):
        result, tokens = self.tokens(" 100001 CALCULATE, 12.34E-5, 9.0, 7-2 $")
        self.assertEqual([t.lexeme for t in tokens if t.kind == TokenKind.NUMBER],
                         ["100001", "12.34E-5", "9.0", "7", "2"])
        self.assertIn("-", [t.lexeme for t in tokens if t.kind == TokenKind.OPERATOR])
        self.assertEqual((), result.diagnostics)

    def test_existing_flag_comments_unchanged(self):
        result, tokens = self.tokens("C THIS IS COMMENTARY $\r\nB BRANCH DESTINATION $\r\n 100001 FINISH $")
        comments = [t.lexeme for t in tokens if t.kind == TokenKind.COMMENT]
        self.assertEqual(["C THIS IS COMMENTARY $", " BRANCH DESTINATION $"], comments)
        self.assertNotIn("IEEE1995_INVALID_DIGITAL_NUMBER", [d.code for d in result.diagnostics])

    def test_multiline_source_spans_remain_lossless(self):
        source = " 100001 OUTPUT, C'HELLO' $\r\n 100002 OUTPUT, X'FA' $"
        result, tokens = self.tokens(source)
        self.assertEqual((), result.diagnostics)
        second = next(t for t in tokens if t.lexeme == "X'FA'")
        self.assertEqual(2, second.span.start.line)
        self.assertEqual(source.index("X'FA'"), second.span.start.offset)


if __name__ == "__main__":
    unittest.main()
