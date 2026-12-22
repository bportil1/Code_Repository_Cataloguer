"""Lossless IEEE 716-1995 concrete syntax projection (ATLAS95-07).

CST nodes describe concrete source segmentation, NOT grammar validation or AST
semantics. Every source character occurs in exactly one ordered leaf, including
comments, whitespace, source terminators, and trailing trivia. Fixed field
observations are annotations, never duplicated source-bearing children.
"""
from __future__ import annotations

from collections import deque

from .ast import GroupNode, TokenNode
from .tokens import TokenKind

SCHEMA = "code-analyzer.atlas.ieee716-1995.cst@1"


def _span_dict(span):
    # SourcePosition contains only integer coordinates.
    return {"start": vars(span.start).copy(), "end": vars(span.end).copy()}


def _leaf(token):
    return {"kind": "token", "token_kind": token.kind.value,
            "text": token.lexeme, "span": _span_dict(token.span)}


def _element(element):
    if isinstance(element, TokenNode):
        return _leaf(element.token)
    if isinstance(element, GroupNode):
        children = [_leaf(element.opener)]
        children.extend(_element(child) for child in element.children)
        if element.closer is not None:
            children.append(_leaf(element.closer))
        return {"kind": "delimiter_group", "span": _span_dict(element.span),
                "balanced": element.closer is not None, "children": children}
    raise TypeError(type(element).__name__)


def _text(node):
    if "children" in node:
        return "".join(_text(child) for child in node["children"])
    return node["text"]


def _top_level_fields(elements):
    """Group only top-level comma-separated elements; nested commas stay nested."""
    children, current = [], []
    def flush():
        if current:
            children.append({"kind": "field_segment", "children": list(current)})
            current.clear()
    for element in elements:
        if (isinstance(element, TokenNode)
                and element.token.kind == TokenKind.PUNCTUATION
                and element.token.lexeme == ","):
            flush()
            children.append({"kind": "field_separator", "children": [_leaf(element.token)]})
        else:
            current.append(_element(element))
    flush()
    return children


def build_cst(parsed):
    """Return JSON-safe, source-verifiable CST from existing lossless envelopes.

    Do not infer grammar validity from boundary shape recognition. Statement
    fields are intentionally lexical annotations, never executable AST nodes.
    """
    from .lexer import lex_source
    from .statement_716_1995 import inspect_fields
    from .standard_profiles import IEEE_716_1995, require_standard_profile

    source = parsed.to_source()
    config = require_standard_profile(IEEE_716_1995).lexer_config()
    lexical = lex_source(source, config=config)
    fields, _ = inspect_fields(source, lexical)
    # Field records may omit incomplete trivia-only tails; map them by overlap,
    # not by position or assumed 1:1 statement counts.
    field_records = deque(fields)
    children = []
    for idx, statement in enumerate(parsed.statements, 1):
        statement_nodes = _top_level_fields(statement.elements)
        if statement.terminator is not None:
            statement_nodes.append({"kind": "terminator", "children": [_leaf(statement.terminator)]})
        rendered = {"kind": "statement", "id": f"stmt-{idx:06d}",
                    "span": _span_dict(statement.span), "terminated": statement.terminator is not None,
                    "children": statement_nodes}
        # Safe metadata: no duplication of source bytes in the child stream.
        # Both streams are source ordered. Earlier observations cannot
        # belong to this or any subsequent statement.
        while field_records and field_records[0].span.start.offset < statement.span.start.offset:
            field_records.popleft()
        relevant = None
        if field_records and field_records[0].span.end.offset <= statement.span.end.offset:
            relevant = field_records.popleft()
        if relevant is not None:
            if relevant.kind in ("comment", "branch_comment"):
                rendered["terminated"] = relevant.terminated
            rendered["kind"] = ("comment_statement" if relevant.kind == "comment"
                                else "branch_comment_statement" if relevant.kind == "branch_comment"
                                else "statement")
            rendered["fixed_fields"] = {"flag": relevant.flag,
                                        "statement_number": relevant.statement_number,
                                        "number_form": relevant.number_form,
                                        "verb_candidate": relevant.verb,
                                        "recognition": "lexical_only"}
        if _text(rendered) != statement.text:
            raise ValueError(f"CST statement reconstruction failed: {idx}")
        children.append(rendered)
    if parsed.trailing_text:
        children.append({"kind": "trailing_trivia", "text": parsed.trailing_text})
    root = {"schema": SCHEMA, "edition": "ieee-716-1995",
            "status": "lossless_concrete_syntax_not_grammar_conformance",
            "source_name": parsed.source_name, "source_length": parsed.source_length,
            "children": children,
            "limitations": ["CST segments and groups are not typed AST constructs",
                            "Only four grammar boundary shapes are currently registered",
                            "Fixed statement fields remain lexical observations"]}
    if _text(root) != source or len(source) != parsed.source_length:
        raise ValueError("CST source reconstruction failed")
    root["source_roundtrip_complete"] = True
    return root


def cst_to_source(tree):
    """Reconstruct source strictly from concrete ordered leaf nodes."""
    return _text(tree)
