"""Original IEEE 716-1995 statement-field fixtures, §§3.2, 15.3, 18.6.14."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.statement_716_1995 import inspect_fields


class Statement1995FieldsTests(unittest.TestCase):
    def setUp(self):
        self.config = analysis_config_from_dialect({"profile": "ieee-716-1995"})

    def inspect(self, text):
        lexed = lex_source(text, config=self.config.lexer)
        self.assertEqual("".join(t.lexeme for t in lexed.tokens), text)
        rows, issues = inspect_fields(text, lexed)
        self.assertEqual([e.code for e in issues], [e.code for e in lexed.diagnostics
                                                    if e.code.startswith("IEEE1995_INVALID_")
                                                    or e.code.startswith("IEEE1995_B_TARGET_")
                                                    or e.code in ("IEEE1995_MISSING_VERB", "IEEE1995_UNTERMINATED_STATEMENT")])
        return rows, lexed.diagnostics

    def test_complete_and_step_only_and_blank_numbers(self):
        rows, issues = self.inspect(" 100001 FINISH $\r\n     02 FINISH $\n       FINISH $\n")
        self.assertFalse(issues)
        self.assertEqual([r.number_form for r in rows], ["full", "step_only", "blank"])
        self.assertEqual(rows[0].statement_number, "100001")
        self.assertEqual(rows[0].test_number, "1000")
        self.assertEqual(rows[0].step_number, "01")
        self.assertEqual(rows[1].step_number, "02")
        self.assertTrue(all(r.terminated and r.verb == "FINISH" for r in rows))

    def test_entry_flag_and_major_field_separators(self):
        rows, issues = self.inspect("E100001 CALCULATE, A, B $\n")
        self.assertFalse(issues)
        self.assertEqual(rows[0].flag, "E")
        self.assertEqual(rows[0].verb, "CALCULATE")
        self.assertEqual(rows[0].separator_count, 2)

    def test_comment_is_not_executable_and_b_requires_number(self):
        rows, issues = self.inspect("B branch origin $\nC annotation $\n       FINISH $\n")
        self.assertEqual([r.kind for r in rows], ["branch_comment", "comment", "executable"])
        self.assertIn("IEEE1995_B_TARGET_MISSING_NUMBER", [d.code for d in issues])
        self.assertEqual(rows[1].verb, None)

    def test_bad_fixed_number_is_reported_without_guessing(self):
        rows, issues = self.inspect(" 1A0001 FINISH $\n")
        self.assertEqual(rows[0].number_form, "invalid")
        self.assertIsNone(rows[0].statement_number)
        self.assertIn("IEEE1995_INVALID_STATNO", [d.code for d in issues])

    def test_branch_at_end_reports_missing_target(self):
        rows, issues = self.inspect("B branch destination $\n")
        self.assertEqual(rows[0].kind, "branch_comment")
        self.assertIn("IEEE1995_B_TARGET_MISSING", [d.code for d in issues])

    def test_missing_dollar_preserves_span(self):
        text = " 100001 FINISH"
        rows, issues = self.inspect(text)
        self.assertFalse(rows[0].terminated)
        self.assertEqual(rows[0].span.end.offset, len(text))
        self.assertIn("IEEE1995_UNTERMINATED_STATEMENT", [d.code for d in issues])

    def test_commentary_error_does_not_cascade_into_branch_target(self):
        _, issues = self.inspect("B unfinished commentary")
        self.assertEqual([d.code for d in issues], ["IEEE1995_UNTERMINATED_COMMENTARY"])


if __name__ == "__main__":
    unittest.main()
