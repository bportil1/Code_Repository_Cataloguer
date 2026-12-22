"""Synthetic ATLAS95 typed AST contract regression (not IEEE conformance)."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.typed_ast_716_1995 import AST_SCHEMA


class TypedASTTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        cls.backend = require_standard_profile("ieee-716-1995").backend

    def parse(self, source):
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        evidence, problems = self.backend.details(parsed, "ieee-716-1995")
        self.assertEqual((), problems)
        return parsed, evidence, evidence["standard_typed_ast"]

    def test_four_registered_boundary_shapes(self):
        cases = (("BEGIN", "PROGRAM", "program_boundary"),
                 ("TERMINATE", "PROGRAM", "program_boundary"),
                 ("BEGIN", "MODULE", "module_boundary"),
                 ("TERMINATE", "MODULE", "module_boundary"))
        for verb, noun, kind in cases:
            with self.subTest(verb=verb, noun=noun):
                src = f" 100001 {verb}, ATLAS {noun} 'UNIT' $"
                _, _, tree = self.parse(src)
                self.assertEqual(AST_SCHEMA, tree["schema"])
                boundary = next(n for n in tree["nodes"] if n["kind"] == kind)
                self.assertEqual(kind, boundary["kind"])
                named = next(n for n in tree["nodes"] if n["kind"] == "name_literal")
                self.assertEqual("name", named["field"])
                span = named["span"]
                self.assertEqual("'UNIT'", src[span["start"]["offset"]:span["end"]["offset"]])
                self.assertFalse(tree["summary"]["grammar_validated"])

    def test_opaque_is_not_recognized(self):
        _, _, tree = self.parse(" 100001 CALCULATE, 1 $\n 100002 FINISH, 1 $")
        self.assertEqual(2, tree["summary"]["opaque_statements"])
        self.assertFalse(any(n["kind"] == "name_literal" for n in tree["nodes"]))

    def test_comment_excluded_and_preserved_in_cst(self):
        src = "C Some words with spaces $\n 100001 FINISH $"
        _, detail, tree = self.parse(src)
        self.assertFalse(any("Some words" in n["name"] for n in tree["nodes"]))
        self.assertEqual("comment_statement", detail["standard_concrete_syntax"]["children"][0]["kind"])

    def test_bad_shape_never_becomes_boundary(self):
        _, _, tree = self.parse(" 100001 BEGIN, ATLAS MODULE $")
        self.assertEqual("unparsed_statement", tree["nodes"][1]["kind"])

    def test_projection_contract(self):
        source = " 100001 BEGIN, ATLAS MODULE 'X' $"
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        detail, _ = self.backend.details(parsed, "ieee-716-1995")
        from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy
        projected = self.backend.project_syntax(build_hierarchy(parsed), detail).to_dict()
        self.assertEqual("code-analyzer.syntax-tree@1", projected["schema"])
        self.assertEqual("ieee716_1995_partial_typed_ast", projected["basis"])
        ids = {node["id"] for node in projected["nodes"]}
        self.assertTrue(all(n["parent_id"] is None or n["parent_id"] in ids for n in projected["nodes"]))
        self.assertTrue(all(n.get("span") for n in projected["nodes"]))

    def test_missing_ast_fails_closed(self):
        from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy
        parsed = parse_tokens(lex_source(" 100001 FINISH $", config=self.cfg.lexer), config=self.cfg.parser)
        with self.assertRaisesRegex(ValueError, "evidence missing"):
            self.backend.project_syntax(build_hierarchy(parsed), {})


if __name__ == "__main__":
    unittest.main()
