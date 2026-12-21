"""Original synthetic §6.3 syntax-subset fixtures. No conformance claim."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source


class DeclarationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        cls.backend = require_standard_profile("ieee-716-1995").backend

    def parse(self, body, wrapped=False):
        source = " 100002 " + body + " $\r\n"
        if wrapped:
            source = (" 100001 BEGIN, ATLAS PROGRAM 'P' $\r\nC note $\r\n"
                      + source + " 100003 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        evidence, errors = self.backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(source, cst_to_source(evidence["standard_concrete_syntax"]))
        ast = evidence["standard_typed_ast"]
        graph = self.backend.project_syntax(build_hierarchy(parsed), evidence).to_dict()
        ids = {n["id"] for n in graph["nodes"]}
        for n in graph["nodes"]:
            self.assertTrue(n["parent_id"] is None or n["parent_id"] in ids)
            a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
            self.assertTrue(0 <= a <= b <= len(source))
            if n["kind"] in ("keyword", "declared_label", "numeric_literal", "type_reference"):
                self.assertEqual(n["name"], source[a:b])
        return ast, evidence["standard_formal_grammar"], source

    def test_variables_multiple_names_and_initializers(self):
        ast, grammar, _ = self.parse(
            "DECLARE, GLOBAL, VARIABLE, 'A', 'B' IS INTEGER INITIAL = 2 OF 3; "
            "'C' IS STRING (8) OF CHAR INITIAL = C'HI'", wrapped=True)
        decl = next(n for n in ast["nodes"] if n["kind"] == "declare_statement")
        self.assertEqual("GLOBAL", decl["fields"]["attribute"])
        kinds = [n["kind"] for n in ast["nodes"]]
        self.assertEqual(2, kinds.count("variable_binding"))
        self.assertEqual(3, kinds.count("declared_label"))
        self.assertIn("initializer_repeat", kinds)
        self.assertIn("string_type", kinds)
        self.assertEqual("declaration_subset_recognized_not_conformance",
                         next(r["status"] for r in grammar["statements"] if r.get("production") == "declare-statement"))
        self.assertFalse(ast["summary"]["grammar_validated"])

    def test_constants_and_types(self):
        cases = [
            ("DECLARE, CONSTANT, 'N' IS -12; 'M' IS 1.25E+2", "constant_binding"),
            ("DECLARE, TYPE, 'STATE' IS ENUMERATION ('OFF', 'ON')", "enumeration_type"),
            ("DECLARE, TYPE, 'V' IS LONG-DECIMAL SUBRANGE -2 THRU 10", "subrange"),
            ("DECLARE, TYPE, 'GRID' IS ARRAY (1 THRU 4, 2 THRU 5) OF STRING (8) OF BIT", "array_type"),
            ("DECLARE, TYPE, 'F' IS FILE OF TEXT", "file_type"),
            ("DECLARE, VARIABLE, 'P' IS CONNECTION (J1, J2)", "connection_type"),
            ("DECLARE, VARIABLE, 'R' IS RECORD OF ['A', 'B' IS INTEGER; 'C' IS BOOLEAN]", "record_type"),
            ("DECLARE, VARIABLE, 'X' IS 'MY TYPE'", "type_reference"),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                ast, _, _ = self.parse(body)
                self.assertIn(expected, [n["kind"] for n in ast["nodes"]])

    def test_nested_initializers(self):
        ast, _, _ = self.parse(
            "DECLARE, VARIABLE, 'A' IS ARRAY (1 THRU 3) OF STRING (4) OF BIT "
            "INITIAL = (3 OF (4 OF B'0'))")
        kinds = [n["kind"] for n in ast["nodes"]]
        self.assertEqual(2, kinds.count("initializer_repeat"))
        self.assertIn("initializer_group", kinds)

    def test_unsupported_or_incomplete_stays_opaque(self):
        for body in ("DECLARE, VARIABLE, 'X' IS ARRAY (1 THRU) OF INTEGER",
                     "DECLARE, TYPE, 'T' IS UNKNOWN",
                     "DECLARE, VARIABLE, 'X' IS INTEGER EXTRA",
                     "DECLARE, VARIABLE, 'X' IS STRING (2.5) OF BIT",
                     "DECLARE, VARIABLE, 'X' IS RECORD OF ['A' IS INTEGER;]",
                     "DECLARE, VARIABLE, 'X' IS INTEGER INITIAL =",
                     "DECLARE, CONSTANT, 'N' IS 3;",
                     "DECLARE, CONSTANT, 'BAD' IS B'2'"):
            with self.subTest(body=body):
                ast, grammar, _ = self.parse(body, wrapped=True)
                self.assertFalse(any(n["kind"] == "declare_statement" for n in ast["nodes"]))
                self.assertTrue(any(r["status"] == "declaration_subset_unrecognized"
                                    for r in grammar["statements"]))

    def test_export_and_parent_spans(self):
        import json
        ast, grammar, source = self.parse(
            "DECLARE, VARIABLE, 'R' IS RECORD OF ['A' IS ARRAY (1 THRU 2) OF INTEGER]",
            wrapped=True)
        json.dumps({"ast": ast, "grammar": grammar})
        by_id = {n["id"]: n for n in ast["nodes"]}
        for n in ast["nodes"]:
            if n["parent_id"] is None:
                continue
            parent = by_id[n["parent_id"]]
            a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
            pa, pb = parent["span"]["start"]["offset"], parent["span"]["end"]["offset"]
            self.assertTrue(pa <= a <= b <= pb, (n["kind"], parent["kind"]))
        self.assertEqual(1, ast["summary"]["declaration_statements"])

    def test_declarations_in_distinct_units_keep_separate_parents(self):
        source = (" 100001 BEGIN, ATLAS MODULE 'M' $\n"
                  " 100002 DECLARE, EXTERNAL, VARIABLE, 'X' IS INTEGER $\n"
                  " 100003 TERMINATE, ATLAS MODULE 'M' $\n"
                  " 100004 BEGIN, ATLAS PROGRAM 'P' $\n"
                  " 100005 DECLARE, VARIABLE, 'X' IS BOOLEAN $\n"
                  " 100006 TERMINATE, ATLAS PROGRAM 'P' $")
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        evidence, _ = self.backend.details(parsed, "ieee-716-1995")
        nodes = evidence["standard_typed_ast"]["nodes"]
        decls = [n for n in nodes if n["kind"] == "declare_statement"]
        self.assertEqual(2, len(decls))
        self.assertNotEqual(decls[0]["parent_id"], decls[1]["parent_id"])
        self.assertEqual("EXTERNAL", decls[0]["fields"]["attribute"])


if __name__ == "__main__":
    unittest.main()
