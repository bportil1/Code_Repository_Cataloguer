"""Original synthetic fixtures for §3.1 program/module structure, not IEEE conformance."""
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy


class StructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        cls.backend = require_standard_profile("ieee-716-1995").backend

    def parse(self, source):
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        detail, failures = self.backend.details(parsed, "ieee-716-1995")
        self.assertFalse(failures)
        ast = detail["standard_typed_ast"]
        graph = self.backend.project_syntax(build_hierarchy(parsed), detail).to_dict()
        return ast, graph

    @staticmethod
    def line(number, body):
        return f" {number:06d} {body} $\n"

    def test_program_container_encloses_opaque_body_and_boundaries(self):
        src = (self.line(100001, "BEGIN, ATLAS PROGRAM 'P'")
               + self.line(100002, "CALCULATE, 1")
               + self.line(999999, "TERMINATE, ATLAS PROGRAM 'P'"))
        ast, graph = self.parse(src)
        unit = next(n for n in ast["nodes"] if n["kind"] == "program_structure")
        self.assertEqual(src.strip('\n'), src[unit["span"]["start"]["offset"]:unit["span"]["end"]["offset"]].strip('\n'))
        children = [n for n in ast["nodes"] if n["parent_id"] == unit["id"]]
        self.assertEqual(["program_boundary", "main_procedural_structure", "program_boundary"],
                         [n["kind"] for n in children])
        procedural = children[1]
        self.assertEqual(["unparsed_statement"], [n["kind"] for n in ast["nodes"]
                                                  if n["parent_id"] == procedural["id"]])
        self.assertTrue(unit["fields"]["paired"])
        self.assertEqual([], ast["structural_diagnostics"])
        self.assertTrue(all(n["parent_id"] is None or
                            any(p["id"] == n["parent_id"] for p in graph["nodes"])
                            for n in graph["nodes"]))

    def test_separate_module_units_are_siblings(self):
        src = (self.line(120000, "BEGIN, ATLAS MODULE 'A'")
               + self.line(129999, "TERMINATE, ATLAS MODULE 'A'")
               + self.line(130000, "BEGIN, ATLAS MODULE 'B'")
               + self.line(139999, "TERMINATE, ATLAS MODULE 'B'"))
        ast, _ = self.parse(src)
        containers = [n for n in ast["nodes"] if n["kind"] == "module_structure"]
        self.assertEqual(2, len(containers))
        self.assertEqual({"atlas95-root"}, {n["parent_id"] for n in containers})
        self.assertEqual(2, ast["summary"]["paired_units"])

    def test_mismatched_name_diagnostic_and_span(self):
        src = self.line(100001, "BEGIN, ATLAS PROGRAM 'A'") + self.line(999999, "TERMINATE, ATLAS PROGRAM 'B'")
        ast, graph = self.parse(src)
        self.assertIn("unit_name_mismatch", [d["code"] for d in ast["structural_diagnostics"]])
        self.assertEqual(0, ast["summary"]["paired_units"])
        self.assertIn("unit_name_mismatch", [d["code"] for d in graph["diagnostics"]])

    def test_unmatched_and_unclosed(self):
        src = self.line(100001, "TERMINATE, ATLAS PROGRAM 'X'") + self.line(120000, "BEGIN, ATLAS MODULE 'A'")
        ast, _ = self.parse(src)
        self.assertEqual({"unmatched_terminate", "unclosed_unit"}, {d["code"] for d in ast["structural_diagnostics"]})

    def test_cross_kind_close_does_not_complete_unit(self):
        src = (self.line(100001, "BEGIN, ATLAS PROGRAM 'P'")
               + self.line(120001, "TERMINATE, ATLAS MODULE 'X'")
               + self.line(999999, "TERMINATE, ATLAS PROGRAM 'P'"))
        ast, _ = self.parse(src)
        self.assertEqual(1, ast["summary"]["paired_units"])
        self.assertIn("mismatched_unit_terminate", [d["code"] for d in ast["structural_diagnostics"]])

    def test_nested_begin_is_diagnostic_not_nested_structure(self):
        src = (self.line(100001, "BEGIN, ATLAS PROGRAM 'P'")
               + self.line(120000, "BEGIN, ATLAS MODULE 'X'")
               + self.line(999999, "TERMINATE, ATLAS PROGRAM 'P'"))
        ast, _ = self.parse(src)
        self.assertEqual(1, ast["summary"]["structure_count"])
        self.assertIn("nested_unit_boundary", [d["code"] for d in ast["structural_diagnostics"]])



if __name__ == "__main__":
    unittest.main()
