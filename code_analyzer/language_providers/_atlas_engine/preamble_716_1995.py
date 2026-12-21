"""Source-anchored preamble candidates for IEEE 716-1995 §§6.1–6.2.

This pass groups main preamble envelopes. Procedure structures are supplied
by the procedure pass. Statement bodies and names require separate analysis.
"""
import re

from .grammar_716_1995 import _flatten
from .tokens import TokenKind

# Formal syntax §18.6.3 lines 58–76. The first four repetitions are
# ordered. DEFINE, DECLARE and IDENTIFY share the final repetition.
_PHASES = {"program": {"INCLUDE": 0, "EXTEND": 1, "REQUIRE": 2,
                        "ESTABLISH": 3, "DEFINE": 4, "DECLARE": 4, "IDENTIFY": 4},
           "module": {"EXTEND": 1, "REQUIRE": 2, "ESTABLISH": 3,
                      "DEFINE": 4, "DECLARE": 4, "IDENTIFY": 4}}


def statement_head(statement):
    """Observe the first verb after the fixed header, using original offsets."""
    if statement.terminator is None:
        return None
    tokens = [t for t in _flatten(statement.elements)
              if t.kind not in (TokenKind.WHITESPACE, TokenKind.NEWLINE,
                                TokenKind.COMMENT, TokenKind.FLAG)]
    if not tokens:
        return None
    prefix = statement.text[:tokens[0].span.start.offset - statement.span.start.offset]
    start = statement.span.start.offset
    if "\n" in prefix or "\r" in prefix:
        start += max(prefix.rfind("\n"), prefix.rfind("\r")) + 1
    relative = start - statement.span.start.offset
    header = statement.text[relative:relative + 7]
    if not re.fullmatch(r"[ E](?:[0-9]{6}| {4}[0-9]{2}| {6})", header):
        return None
    body = [t for t in tokens if t.span.start.offset >= start + 7]
    return body[0] if body and body[0].kind == TokenKind.IDENTIFIER else None


def group_preambles(nodes, parsed, positions, add, diagnostics, records=None):
    """Reparent contiguous candidate envelopes under their unit container."""
    records = records or {}
    by_statement = {f"stmt-{i:06d}": stmt for i, stmt in enumerate(parsed.statements, 1)}
    by_parent = {}
    for node in nodes:
        by_parent.setdefault(node["parent_id"], []).append(node)
    units = [n for n in nodes if n["kind"] in ("program_structure", "module_structure")]
    before, after = {}, {}
    for unit in units:
        kind = unit["fields"]["unit"]
        children = by_parent.get(unit["id"], [])
        begin = next((n for n in children if n["kind"] in ("program_boundary", "module_boundary")
                      and n["fields"]["action"] == "begin"), None)
        if begin is None:
            continue
        candidates = []
        phase = -1
        blocked = False
        for child in children[children.index(begin) + 1:]:
            if child["kind"] in ("program_boundary", "module_boundary"):
                break
            if child["kind"] not in ("unparsed_statement", "define_procedure_structure"):
                break
            stmt = by_statement.get(child.get("statement_id"))
            token = statement_head(stmt) if stmt else None
            head = token.lexeme if token else None
            if head not in _PHASES[kind]:
                if kind == "module" and head == "INCLUDE":
                    diagnostics.append({"code": "include_in_module_preamble",
                        "message": "INCLUDE belongs to a program preamble (§6.8)",
                        "severity": "error", "statement_id": child["statement_id"],
                        "span": child["span"]})
                break
            next_phase = _PHASES[kind][head]
            if next_phase < phase:
                diagnostics.append({"code": "preamble_order_candidate",
                    "message": "Preamble candidate occurs after a later formal syntax group (§18.6.3)",
                    "severity": "warning", "statement_id": child["statement_id"],
                    "span": child["span"]})
            phase = max(phase, next_phase)
            candidates.append((child, token))
            if head == "DEFINE" and child["kind"] != "define_procedure_structure" and not records.get(child.get("statement_id"), {}).get("signal_tree"):
                # DEFINE can introduce a multi-statement structure. Do not
                # classify its body or subsequent declarations prematurely.
                blocked = True
                break
        if not candidates and kind == "program":
            continue
        if candidates:
            span = positions.span(candidates[0][0]["span"]["start"]["offset"],
                                  candidates[-1][0]["span"]["end"]["offset"])
        else:
            offset = begin["span"]["end"]["offset"]
            span = positions.span(offset, offset)
        preamble = add(f"atlas95-preamble-{unit['id']}", unit["id"],
                       f"{kind}_preamble_structure", f"{kind.capitalize()} preamble",
                       span, "preamble", "candidate_structure",
                       fields={"grammar_reference": "6.1.1" if kind == "program" else "6.1.2",
                               "formal_lines": "58–65" if kind == "program" else "67–73",
                               "recognition": "statement_head_candidates_only",
                               "continuation_pending": blocked})
        nodes.pop()  # add() appends; place this node in source order below
        if candidates:
            before[candidates[0][0]["id"]] = preamble
        else:
            after[begin["id"]] = preamble
        for child, token in candidates:
            child["parent_id"] = preamble["id"]
            if child["kind"] == "define_procedure_structure":
                continue
            child["kind"] = "preamble_statement_candidate"
            child["name"] = token.lexeme
            child["status"] = "head_candidate_only"
            child["fields"]["preamble_head_candidate"] = token.lexeme
            keyword = add(f"{child['id']}-keyword", child["id"], "keyword",
                          token.lexeme, positions.span(token.span.start.offset, token.span.end.offset),
                          "keyword", "lexical_capture")
            nodes.pop()
            after[child["id"]] = keyword
    ordered = []
    for node in nodes:
        if node["id"] in before:
            ordered.append(before[node["id"]])
        ordered.append(node)
        if node["id"] in after:
            ordered.append(after[node["id"]])
    nodes[:] = ordered
