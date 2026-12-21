"""Synthetic procedure syntax, containment and recovery tests (§6.6)."""
import json
import unittest

from code_analyzer.language_providers._atlas_engine import analysis_config_from_dialect, lex_source
from code_analyzer.language_providers._atlas_engine.parser import parse_tokens
from code_analyzer.language_providers._atlas_engine.standard_profiles import require_standard_profile
from code_analyzer.language_providers._atlas_engine.cst_716_1995 import cst_to_source
from code_analyzer.language_providers._atlas_engine.hierarchy import build_hierarchy


class ProcedureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = analysis_config_from_dialect({"profile": "ieee-716-1995"})
        cls.backend = require_standard_profile("ieee-716-1995").backend

    @staticmethod
    def line(body):
        return " 100001 " + body + " $\r\n"

    def parse(self, middle):
        source = self.line("BEGIN, ATLAS PROGRAM 'P'") + middle + self.line("TERMINATE, ATLAS PROGRAM 'P'")
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        evidence, errors = self.backend.details(parsed, "ieee-716-1995")
        self.assertFalse(errors)
        self.assertEqual(source, cst_to_source(evidence["standard_concrete_syntax"]))
        ast = evidence["standard_typed_ast"]
        graph = self.backend.project_syntax(build_hierarchy(parsed), evidence).to_dict()
        json.dumps(graph)
        nodes = {n["id"]: n for n in ast["nodes"]}
        for n in nodes.values():
            if n["parent_id"] is not None:
                parent = nodes[n["parent_id"]]
                a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
                pa, pb = parent["span"]["start"]["offset"], parent["span"]["end"]["offset"]
                self.assertTrue(pa <= a <= b <= pb, (n["kind"], parent["kind"], a, b, pa, pb))
        return ast, evidence, source

    def test_parameters_local_declarations_and_leave(self):
        l = self.line
        ast, _, source = self.parse(
            l("DEFINE, 'PROC', GLOBAL, PROCEDURE ('A', 'B' IS INTEGER, 'C' IS STRING (4) OF BIT) RESULT ('R' IS BOOLEAN)")
            + "C comment between header and local preamble $\r\n"
            + l("DECLARE, VARIABLE, 'X' IS INTEGER")
            + l("CALCULATE, 'X'") + l("LEAVE, 'PROC'") + l("END, 'PROC'")
            + l("DECLARE, CONSTANT, 'AFTER' IS 1"))
        kinds = [n["kind"] for n in ast["nodes"]]
        self.assertEqual(1, kinds.count("define_procedure_structure"))
        self.assertEqual(1, kinds.count("local_preamble_structure"))
        self.assertEqual(3, kinds.count("procedure_parameter"))
        self.assertEqual(4, kinds.count("parameter_label"))
        self.assertIn("procedure_result", kinds)
        self.assertIn("leave_procedure_statement", kinds)
        self.assertIn("end_procedure_statement", kinds)
        self.assertFalse(ast["structural_diagnostics"])
        pre = next(n for n in ast["nodes"] if n["kind"] == "program_preamble_structure")
        self.assertEqual(["define_procedure_structure", "declare_statement"],
                         [n["kind"] for n in ast["nodes"] if n["parent_id"] == pre["id"]])
        for n in ast["nodes"]:
            if n["kind"] == "parameter_label":
                a, b = n["span"]["start"]["offset"], n["span"]["end"]["offset"]
                self.assertEqual(n["name"], source[a:b])

    def test_external_timed_and_empty_body(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'T', EXTERNAL, TIMED DIGITAL, PROCEDURE") + l("END, 'T'"))
        proc = next(n for n in ast["nodes"] if n["kind"] == "define_procedure_structure")
        self.assertTrue(proc["fields"]["timed_digital"])
        self.assertEqual("EXTERNAL", proc["fields"]["attribute"])
        self.assertTrue(proc["fields"]["name_matches"])
        self.assertFalse(ast["structural_diagnostics"])

    def test_mismatch_unclosed_and_external_body(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'A', EXTERNAL, PROCEDURE") + l("LEAVE, 'B'") + l("END, 'C'")
                               + l("DEFINE, 'D', PROCEDURE"))
        codes = {d["code"] for d in ast["structural_diagnostics"]}
        self.assertTrue({"procedure_name_mismatch", "leave_procedure_name_mismatch",
                         "external_procedure_body", "unclosed_procedure"} <= codes)

    def test_local_attributes_and_nested_recovery(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'A', PROCEDURE")
                               + l("DECLARE, GLOBAL, VARIABLE, 'X' IS INTEGER")
                               + l("DEFINE, 'B', PROCEDURE") + l("END, 'B'") + l("END, 'A'"))
        codes = {d["code"] for d in ast["structural_diagnostics"]}
        self.assertIn("local_declaration_attribute", codes)
        self.assertIn("nested_procedure_definition", codes)
        self.assertEqual(2, ast["summary"]["procedure_structures"])

    def test_entry_flag_in_body_is_reported(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'P', PROCEDURE") + "E100002 CALCULATE, 1 $\n" + l("END, 'P'"))
        self.assertIn("entry_in_procedure", [d["code"] for d in ast["structural_diagnostics"]])

    def test_late_local_declaration_is_not_grouped(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'P', PROCEDURE") + l("CALCULATE, 1")
                               + l("DECLARE, VARIABLE, 'X' IS INTEGER") + l("END, 'P'"))
        self.assertIn("late_local_declaration", [d["code"] for d in ast["structural_diagnostics"]])
        self.assertFalse(any(n["kind"] == "local_preamble_structure" for n in ast["nodes"]))

    def test_nonprocedure_define_and_bad_parameter_stay_opaque(self):
        l = self.line
        ast, _, _ = self.parse(l("DEFINE, 'S', SIGNAL") + l("DEFINE, 'P', PROCEDURE ('X' INTEGER)"))
        self.assertEqual(0, ast["summary"]["procedure_structures"])
        self.assertFalse(any(n["kind"] == "define_procedure_statement" for n in ast["nodes"]))

    def test_no_pairing_across_units(self):
        l = self.line
        source = (l("BEGIN, ATLAS MODULE 'A'") + l("DEFINE, 'P', PROCEDURE")
                  + l("TERMINATE, ATLAS MODULE 'A'") + l("BEGIN, ATLAS MODULE 'B'")
                  + l("END, 'P'") + l("TERMINATE, ATLAS MODULE 'B'"))
        parsed = parse_tokens(lex_source(source, config=self.cfg.lexer), config=self.cfg.parser)
        evidence, _ = self.backend.details(parsed, "ieee-716-1995")
        ast = evidence["standard_typed_ast"]
        self.assertIn("unclosed_procedure", [d["code"] for d in ast["structural_diagnostics"]])
        self.assertFalse(next(n for n in ast["nodes"] if n["kind"] == "define_procedure_structure")["fields"]["closed"])


if __name__ == "__main__":
    unittest.main()
