"""Conservative, edition-specific, typed syntax for IEEE 716-1995.

ATLAS95-08 establishes the AST contract and projects ONLY exact registered
formal boundary shapes. Unrecognized statements remain opaque and commentary
remains in the lossless CST, not executable syntax. Container pairing, scope,
flow and hardware semantics are deferred to later sprints. ATLAS95-09 adds
source-verified top-level program/module containers and boundary diagnostics.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from ..contracts import SYNTAX_TREE_SCHEMA
from .hierarchy import SyntaxHierarchy

AST_SCHEMA = "code-analyzer.atlas.ieee716-1995.typed-ast@1"
_PRODUCTIONS = {
    "begin-atlas-program-statement": ("program_boundary", "begin", "program"),
    "terminate-atlas-program-statement": ("program_boundary", "terminate", "program"),
    "begin-atlas-module-statement": ("module_boundary", "begin", "module"),
    "terminate-atlas-module-statement": ("module_boundary", "terminate", "module"),
}
_RECOGNIZED = "boundary_shape_recognized_not_conformance"


def build_typed_ast(parsed, grammar, cst):
    """Return edition-specific AST nodes; never infer meaning for unmatched text.

    Every significant named child has a true source span. Full original text,
    trivia and malformed statement text remain authoritative in the CST.
    """
    from ..python_syntax import SourcePositions
    source = parsed.to_source()
    if not cst.get("source_roundtrip_complete") or cst["source_length"] != len(source):
        raise ValueError("Typed AST requires a source-verified 1995 CST")
    records = {r["statement_id"]: r for r in grammar["statements"]}
    positions = SourcePositions(source)
    nodes = []

    def add(node_id, parent, kind, name, span, field, status, **extra):
        node = {"id": node_id, "parent_id": parent, "kind": kind,
                "name": name, "span": span, "navigation_span": span,
                "span_quality": "source", "field": field,
                "field_index": None, "status": status,
                "syntax_role": "statement" if field == "body" else "syntax",
                "fields": {}, **extra}
        nodes.append(node)
        return node

    root_id = "atlas95-root"
    add(root_id, None, "source_unit", parsed.source_name or "ATLAS source",
        positions.span(0, len(source)), None, "partial_grammar")
    diagnostics = []
    active = None
    paired_count = 0
    structure_count = 0

    def issue(code, message, sid, span, **details):
        diagnostics.append({"code": code, "message": message,
                            "statement_id": sid, "span": span,
                            "severity": "error", **details})

    for index, statement in enumerate(parsed.statements, 1):
        sid = f"stmt-{index:06d}"
        record = records.get(sid, {})
        span = {"start": vars(statement.span.start), "end": vars(statement.span.end)}
        cst_row = cst["children"][index - 1]
        # Comments are source-only trivia. They must not change program/module
        # pairing or create executable AST children.
        if cst_row["kind"] in ("comment_statement", "branch_comment_statement"):
            continue
        if record.get("status") == _RECOGNIZED and record.get("production") in _PRODUCTIONS:
            kind, action, unit = _PRODUCTIONS[record["production"]]
            name_capture = record.get("captures", {}).get("name")
            raw_name = name_capture["lexeme"] if name_capture else None
            if action == "begin":
                parent = root_id
                if active is not None:
                    issue("nested_unit_boundary", "A program/module BEGIN occurs before the preceding unit terminates",
                          sid, span, open_statement_id=active["begin_statement_id"])
                    # This boundary is retained within the open unit, but it
                    # does not introduce a fictitious nested C/ATLAS unit.
                    parent = active["id"]
                else:
                    structure_count += 1
                    structure_id = f"atlas95-unit-{sid}"
                    container = add(structure_id, root_id,
                                    f"{unit}_structure", f"ATLAS {unit.upper()}", span,
                                    "body", "partial_structure",
                                    statement_id=sid,
                                    fields={"unit": unit, "begin_statement_id": sid,
                                            "declared_name": raw_name, "paired": False,
                                            "structural_reference": "§3.1.1" if unit == "program" else "§3.1.2"})
                    active = {"id": structure_id, "unit": unit,
                              "begin_statement_id": sid, "name": raw_name,
                              "begin_offset": statement.span.start.offset,
                              "container": container}
                    parent = structure_id
            else:
                parent = root_id
                if active is None:
                    issue("unmatched_terminate", "TERMINATE has no corresponding open unit", sid, span)
                elif active["unit"] != unit:
                    parent = active["id"]
                    issue("mismatched_unit_terminate", "TERMINATE type does not match the open unit", sid, span,
                          expected_unit=active["unit"], actual_unit=unit)
                else:
                    parent = active["id"]
                    if active["name"] != raw_name:
                        issue("unit_name_mismatch", "BEGIN and TERMINATE names differ", sid, span,
                              begin_name=active["name"], terminate_name=raw_name)
                    else:
                        paired_count += 1
                        active["container"]["fields"]["paired"] = True
                    active["container"]["fields"]["terminate_statement_id"] = sid
                    active["container"]["fields"]["boundary_name_matches"] = active["name"] == raw_name
                    # Preserve exact enclosing span even when names disagree;
                    # structural closure is distinct from valid naming.
                    active["container"]["span"] = positions.span(active["begin_offset"], statement.span.end.offset)
                    active["container"]["navigation_span"] = active["container"]["span"]
                    active = None
            values = {"action": action, "unit": unit, "production": record["production"],
                      "grammar_reference": record["reference"],
                      "formal_lines": record["formal_lines"],
                      "recognition": "exact_boundary_shape_only"}
            node = add(f"atlas95-{sid}", parent, kind,
                       f"{action.upper()} ATLAS {unit.upper()}", span,
                       "body", "partial_grammar", statement_id=sid, fields=values)
            if name_capture is not None:
                name_span = name_capture["span"]
                begin, end = name_span["start"]["offset"], name_span["end"]["offset"]
                if not (statement.span.start.offset <= begin <= end <= statement.span.end.offset):
                    raise ValueError("Grammar capture escapes the source statement")
                if source[begin:end] != name_capture["lexeme"]:
                    raise ValueError("Grammar capture does not match original source")
                add(f"atlas95-{sid}-name", node["id"], "name_literal",
                    name_capture["lexeme"], name_span, "name", "grammar_capture",
                    statement_id=sid, fields={"raw_literal": name_capture["lexeme"]})
        else:
            add(f"atlas95-{sid}", active["id"] if active else root_id,
                "unparsed_statement", "Unsupported statement", span, "body",
                "production_pending", statement_id=sid,
                fields={"grammar_status": record.get("status", "production_pending")})
    if active is not None:
        issue("unclosed_unit", "BEGIN has no matching TERMINATE before end of source",
              active["begin_statement_id"], active["container"]["span"], unit=active["unit"])
        active["container"]["fields"]["unclosed"] = True
        active["container"]["span"] = positions.span(active["begin_offset"], len(source))
        active["container"]["navigation_span"] = active["container"]["span"]

    from .procedures_716_1995 import group_procedures
    from .preamble_716_1995 import group_preambles
    group_procedures(nodes, parsed, records, positions, add, diagnostics)
    group_preambles(nodes, parsed, positions, add, diagnostics, records)

    # Replace only fully consumed supported DECLARE shapes. The source
    # statement keeps its existing identity and preamble parent.
    inserted = {}
    remove_ids = set()
    for node in list(nodes):
        record = records.get(node.get("statement_id"), {})
        procedure = node["fields"].get("project_procedure_tree", False)
        tree = (record.get("procedure_tree") if procedure else
                record.get("declaration_tree") or record.get("requirement_tree") or record.get("signal_tree") or record.get("event_tree") or record.get("digital_tree") or record.get("extension_tree") or record.get("complex_tree") or record.get("calculation_tree") or record.get("databus_tree") or record.get("io_tree") or record.get("timing_tree") or record.get("conditional_tree") or record.get("iteration_tree") or record.get("transfer_tree") or record.get("single_action_tree") or record.get("multiple_action_tree") or record.get("digital_statement_tree"))
        if not tree or (not procedure and node["kind"] not in ("unparsed_statement", "preamble_statement_candidate")):
            continue
        node.update(kind=tree["kind"], name=tree["name"], status="partial_grammar",
                    span=tree["span"], navigation_span=tree["span"],
                    fields={**tree["fields"], "production": record.get("production", "declare-statement"),
                            "recognition": "supported_subset_only",
                            **({"raw_name": tree["children"][0][1]["name"]}
                               if tree["kind"] == "define_digital_configuration_statement" else {})})
        remove_ids.add(node["id"] + "-keyword")
        descendants = []
        def project(child, parent_id, field, index):
            child_id = f"{node['id']}-{'proc' if procedure else 'decl'}-{len(descendants):06d}"
            projected = add(child_id, parent_id, child["kind"], child["name"], child["span"],
                            field, "partial_grammar", fields=child["fields"], field_index=index)
            nodes.pop()
            descendants.append(projected)
            for j, (subfield, subnode) in enumerate(child["children"]):
                project(subnode, child_id, subfield, j)
        for j, (field, child) in enumerate(tree["children"]):
            project(child, node["id"], field, j)
        inserted[node["id"]] = descendants
    ordered = []
    for node in nodes:
        if node["id"] not in remove_ids:
            ordered.append(node)
            ordered.extend(inserted.get(node["id"], ()))
    nodes[:] = ordered

    from .digital_config_716_1995 import group_digital
    group_digital(nodes, records, positions, add, diagnostics)
    from .complex_signals_716_1995 import group_complex
    group_complex(nodes, records, positions, add, diagnostics)
    from .procedural_716_1995 import group_main_procedures
    group_main_procedures(nodes, parsed, positions, add)
    from .iterations_716_1995 import group_control_structures
    group_control_structures(nodes, records, positions, add, diagnostics)
    from .timing_716_1995 import group_timing
    group_timing(nodes, records, positions, add, diagnostics)
    from .fields_716_1995 import annotate_fields
    annotate_fields(nodes, source, positions, add)
    from .nouns_modifiers_716_1995 import annotate_vocabulary
    annotate_vocabulary(nodes, source, positions, add)

    summary = {"node_count": len(nodes),
               "node_kinds": dict(sorted(Counter(n["kind"] for n in nodes).items())),
               "recognized_boundary_shapes": sum(n["kind"] in ("program_boundary", "module_boundary") for n in nodes),
               "opaque_statements": sum(n["kind"] == "unparsed_statement" for n in nodes),
               "declaration_statements": sum(n["kind"] == "declare_statement" for n in nodes),
               "procedure_structures": sum(n["kind"] == "define_procedure_structure" for n in nodes),
               "grammar_validated": False, "semantics_verified": False,
               "structure_count": structure_count, "paired_units": paired_count,
               "structural_diagnostic_count": len(diagnostics)}
    return {"schema": AST_SCHEMA, "edition": "ieee-716-1995",
            "status": "partial_typed_syntax_not_conformance",
            "root_ids": [root_id], "nodes": nodes, "summary": summary,
            "structural_diagnostics": diagnostics,
            "limitations": ["Boundary shapes, preamble candidates and a DECLARE syntax subset recognized",
                            "Preamble grouping is provisional; other DEFINE bodies, procedural grammar and scope pending",
                            "Declaration types and initializers are syntactic only; compatibility and scope are unverified",
                            "Opaque statements are not grammar-validated",
                            "Commentary and complete source retained in CST"]}


@dataclass(frozen=True)
class Typed1995Hierarchy(SyntaxHierarchy):
    """Expose the typed AST in the existing provider-neutral graph contract."""

    structural_diagnostics: tuple = ()

    def to_dict(self):
        counts = Counter(n["kind"] for n in self.nodes)
        return {"schema": SYNTAX_TREE_SCHEMA, "language": "atlas",
                "basis": "ieee716_1995_partial_typed_ast",
                "trivia_policy": "lossless_standard_concrete_syntax_artifact",
                "root_ids": [n["id"] for n in self.nodes if n["parent_id"] is None],
                "nodes": list(self.nodes),
                "diagnostics": [d.to_dict() for d in self.diagnostics] + list(self.structural_diagnostics),
                "summary": {"node_count": len(self.nodes), "node_kinds": dict(sorted(counts.items())),
                            "recognized_boundary_shapes": counts["program_boundary"] + counts["module_boundary"],
                            "opaque_statements": counts["unparsed_statement"],
                            "declaration_statements": counts["declare_statement"],
                            "procedure_structures": counts["define_procedure_structure"],
                            "grammar_validated": False, "semantics_verified": False,
                            "structural_diagnostic_count": len(self.structural_diagnostics)}}


def project_typed_syntax(lexical, evidence):
    ast = evidence.get("standard_typed_ast")
    if not ast or ast.get("schema") != AST_SCHEMA:
        raise ValueError("1995 typed AST evidence missing; no lexical AST fallback permitted")
    return Typed1995Hierarchy(tuple(ast["nodes"]), lexical.diagnostics,
                              tuple(ast.get("structural_diagnostics", ())))
