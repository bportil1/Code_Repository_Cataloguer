"""Conservative, edition-specific, typed syntax for IEEE 716-1995.

ATLAS95-08 establishes the AST contract and projects ONLY exact registered
formal boundary shapes. Unrecognized statements remain opaque and commentary
remains in the lossless CST, not executable syntax. Container pairing, scope,
flow and hardware semantics are deferred to later sprints.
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
    for index, statement in enumerate(parsed.statements, 1):
        sid = f"stmt-{index:06d}"
        record = records.get(sid, {})
        span = {"start": vars(statement.span.start), "end": vars(statement.span.end)}
        if record.get("status") == _RECOGNIZED and record.get("production") in _PRODUCTIONS:
            kind, action, unit = _PRODUCTIONS[record["production"]]
            values = {"action": action, "unit": unit, "production": record["production"],
                      "grammar_reference": record["reference"],
                      "formal_lines": record["formal_lines"],
                      "recognition": "exact_boundary_shape_only"}
            node = add(f"atlas95-{sid}", root_id, kind,
                       f"{action.upper()} ATLAS {unit.upper()}", span,
                       "body", "partial_grammar", statement_id=sid, fields=values)
            # Only a grammar-captured name becomes a typed child. This is not a
            # declaration or a symbol, and should never resolve cross-file names.
            name_capture = record.get("captures", {}).get("name")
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
            cst_row = cst["children"][index-1]
            # Comment statements are trivia in the AST; preserve all bytes in
            # the CST. An opaque source statement never impersonates grammar.
            if cst_row["kind"] in ("comment_statement", "branch_comment_statement"):
                continue
            add(f"atlas95-{sid}", root_id, "unparsed_statement",
                "Unsupported statement", span, "body", "production_pending",
                statement_id=sid,
                fields={"grammar_status": record.get("status", "production_pending")})

    summary = {"node_count": len(nodes),
               "node_kinds": dict(sorted(Counter(n["kind"] for n in nodes).items())),
               "recognized_boundary_shapes": sum(n["kind"] in ("program_boundary", "module_boundary") for n in nodes),
               "opaque_statements": sum(n["kind"] == "unparsed_statement" for n in nodes),
               "grammar_validated": False, "semantics_verified": False}
    return {"schema": AST_SCHEMA, "edition": "ieee-716-1995",
            "status": "partial_typed_syntax_not_conformance",
            "root_ids": [root_id], "nodes": nodes, "summary": summary,
            "limitations": ["Only four boundary statement shapes recognized",
                            "No pairing, declaration or scope semantics",
                            "Opaque statements are not grammar-validated",
                            "Commentary and complete source retained in CST"]}


@dataclass(frozen=True)
class Typed1995Hierarchy(SyntaxHierarchy):
    """Expose the typed AST in the existing provider-neutral graph contract."""

    def to_dict(self):
        counts = Counter(n["kind"] for n in self.nodes)
        return {"schema": SYNTAX_TREE_SCHEMA, "language": "atlas",
                "basis": "ieee716_1995_partial_typed_ast",
                "trivia_policy": "lossless_standard_concrete_syntax_artifact",
                "root_ids": [n["id"] for n in self.nodes if n["parent_id"] is None],
                "nodes": list(self.nodes),
                "diagnostics": [d.to_dict() for d in self.diagnostics],
                "summary": {"node_count": len(self.nodes), "node_kinds": dict(sorted(counts.items())),
                            "recognized_boundary_shapes": counts["program_boundary"] + counts["module_boundary"],
                            "opaque_statements": counts["unparsed_statement"],
                            "grammar_validated": False, "semantics_verified": False}}


def project_typed_syntax(lexical, evidence):
    ast = evidence.get("standard_typed_ast")
    if not ast or ast.get("schema") != AST_SCHEMA:
        raise ValueError("1995 typed AST evidence missing; no lexical AST fallback permitted")
    return Typed1995Hierarchy(tuple(ast["nodes"]), lexical.diagnostics)
