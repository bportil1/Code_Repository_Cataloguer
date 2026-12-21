"""1995 bootstrap routing and source preservation; no conformance claim."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from code_analyzer.language_providers._atlas_engine import (
    analysis_config_from_dialect, analyze_source, lex_source, validate_source,
)
from code_analyzer.language_providers._atlas_engine.standard_profiles import (
    IEEE_716_1995, standard_catalog,
)
from code_analyzer.atlas_profile_options import render_standard_profile_options


class Profile1995Tests(unittest.TestCase):
    def setUp(self):
        self.config = analysis_config_from_dialect({"profile": IEEE_716_1995})

    def test_comment_and_branch_are_not_words(self):
        source = "C A comment with several words $\r\nB branch note $\r\n 100001 FINISH $\r\n"
        result = lex_source(source, config=self.config.lexer)
        self.assertEqual("".join(t.lexeme for t in result.tokens), source)
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == "comment"],
                         ["C A comment with several words $", " branch note $"])
        self.assertEqual([t.lexeme for t in result.tokens if t.kind.value == "flag"], ["B"])
        artifact = analyze_source(source, config=self.config).to_dict()
        self.assertFalse(any(n["name"] == "comment" for n in artifact["structural_ast"]["nodes"]))
        self.assertEqual(artifact["summary"]["statement_count"], 1)
        self.assertEqual(artifact["structural_ast"]["basis"], "ieee716_1995_lexical_bootstrap")

    def test_edition_is_independent_and_partial(self):
        source = " 100001 FINISH $\n"
        artifact = analyze_source(source, config=self.config).to_dict()
        self.assertEqual(artifact["configuration"]["standard_profile"]["id"], IEEE_716_1995)
        self.assertEqual(artifact["standard_coverage_ledger"]["summary"]["verified"], 0)
        self.assertNotIn("standard_outer_grammar", artifact)
        self.assertNotIn("standard_transfer_evidence", artifact)
        self.assertFalse(artifact["interpretation"]["grammar_validated"])
        self.assertEqual(validate_source(source, config=self.config)["configuration"]["standard_profile"]["id"], IEEE_716_1995)
        with self.assertRaises(ValueError):
            analysis_config_from_dialect({"profile": IEEE_716_1995, "terminators": [";"]})

    def test_selector_and_file_response(self):
        from code_analyzer.source_analysis import atlas_syntax_response
        template = (Path(__file__).parents[1] / "code_analyzer/web/templates/report.html").read_text()
        self.assertIn('value="ieee-716-1995" data-standard-profile="true" selected',
                      render_standard_profile_options(template))
        self.assertIn(IEEE_716_1995, [p["id"] for p in standard_catalog()["profiles"]])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.as").write_text("C a note $\n 100001 FINISH $\n")
            response = atlas_syntax_response("demo.as", root, self.config)
            self.assertNotIn("control_flow_view", response)

    def test_unterminated_comment_and_context(self):
        result = lex_source("C missing terminator", config=self.config.lexer)
        self.assertEqual(result.diagnostics[0].code, "IEEE1995_UNTERMINATED_COMMENTARY")
        result = lex_source(" 100001 CALCULATE, C $\n", config=self.config.lexer)
        self.assertFalse(any(t.kind.value == "comment" for t in result.tokens))


if __name__ == "__main__":
    unittest.main()
