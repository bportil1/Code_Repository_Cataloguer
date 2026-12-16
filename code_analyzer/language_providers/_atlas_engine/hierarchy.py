"""Conservative block candidates and detailed source-linked syntax projection.

A block is a lexical pairing under explicit rules, not an ATLAS grammar,
execution scope, or semantic declaration. Existing statements are authoritative.
The flat parent-linked representation permits iterative traversal at any depth.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any

from .ast import GroupNode, ParseDiagnostic, ParseResult, TokenNode
from .tokens import SourceSpan, Token, TokenKind

from ..contracts import SYNTAX_TREE_SCHEMA
_TRIVIA = {TokenKind.WHITESPACE, TokenKind.NEWLINE, TokenKind.COMMENT, TokenKind.FLAG}


@dataclass(frozen=True)
class BlockRule:
    opener: str
    closer: str

    def __post_init__(self):
        for key in ("opener", "closer"):
            value = getattr(self, key)
            if not isinstance(value, str) or not value.split() or not all((w[0].isalpha() or w[0] == "_")
                    and all(c.isalnum() or c == "_" for c in w[1:]) for w in value.split()):
                raise ValueError("Block phrases must contain identifier words separated by whitespace")
            object.__setattr__(self, key, " ".join(value.upper().split()))


DEFAULT_BLOCK_RULES = (BlockRule("BEGIN", "END"),)


def validate_block_rules(rules: tuple[BlockRule, ...]) -> None:
    if not isinstance(rules, tuple) or any(not isinstance(rule, BlockRule) for rule in rules):
        raise ValueError("block_rules must be a tuple of BlockRule objects")
    opens = {rule.opener for rule in rules}
    closes = {rule.closer for rule in rules}
    if len(opens) != len(rules) or len(closes) != len(rules) or opens & closes:
        raise ValueError("Block opening and closing phrases must be distinct and unambiguous")


def _leading_words(statement):
    """Ignore trivia and an optional numeric prefix; never look inside groups or strings."""
    significant = (item for item in statement.elements
                   if not isinstance(item, TokenNode) or item.token.kind not in _TRIVIA)
    first = next(significant, None)
    if isinstance(first, TokenNode) and first.token.kind == TokenKind.NUMBER:
        first = next(significant, None)
    words = []
    while isinstance(first, TokenNode) and first.token.kind == TokenKind.IDENTIFIER:
        words.append(first.token.lexeme.upper())
        first = next(significant, None)
    # Exact closers must consume the entire significant statement body.
    return tuple(words), first is None


@dataclass(frozen=True)
class SyntaxHierarchy:
    nodes: tuple[dict[str, Any], ...]
    diagnostics: tuple[ParseDiagnostic, ...]

    def summary(self) -> dict[str, Any]:
        counts = Counter(node["kind"] for node in self.nodes)
        blocks = Counter(node["status"] for node in self.nodes if node["kind"] == "block_candidate")
        return {"node_count": len(self.nodes), "node_kinds": dict(sorted(counts.items())),
                "complete_block_candidates": blocks["paired"],
                "incomplete_block_candidates": blocks["unclosed"],
                "unpaired_closing_statements": sum(n.get("boundary_role") == "unpaired_closer" for n in self.nodes),
                "hierarchy_diagnostics_by_code": dict(sorted(Counter(d.code for d in self.diagnostics).items())),
                "grammar_validated": False}

    def to_dict(self) -> dict[str, Any]:
        return {"schema": SYNTAX_TREE_SCHEMA, "language": "atlas",
                "basis": "lexical_structure_and_configured_block_candidates",
                "trivia_policy": "original_statement_elements_and_trailing_text_preserved_in_provider_artifact",
                "root_ids": [n["id"] for n in self.nodes if n["parent_id"] is None],
                "nodes": list(self.nodes), "diagnostics": [d.to_dict() for d in self.diagnostics],
                "summary": self.summary()}


def build_hierarchy(parsed: ParseResult, rules: tuple[BlockRule, ...] = DEFAULT_BLOCK_RULES) -> SyntaxHierarchy:
    validate_block_rules(rules)
    open_rules = sorted(((tuple(r.opener.split()), r) for r in rules), key=lambda x: -len(x[0]))
    close_rules = {tuple(r.closer.split()): r for r in rules}
    nodes: list[dict[str, Any]] = []
    stack: list[tuple[BlockRule, dict, SourceSpan]] = []
    diagnostics = []
    severity = "error" if parsed.strict else "warning"

    def add(node_id, kind, name, parent, span, sid, status, **extra):
        record = {"id": node_id, "kind": kind, "name": name, "parent_id": parent,
                  "span": asdict(span), "statement_id": sid, "status": status,
                  "syntax_role": "statement" if kind == "statement" else "syntax", **extra}
        nodes.append(record)
        return record

    for i, stmt in enumerate(parsed.statements, 1):
        sid = f"stmt-{i:06d}"
        words, exact = _leading_words(stmt)
        close = close_rules.get(words) if exact and stmt.terminator else None
        opener = next((r for phrase, r in open_rules if words[:len(phrase)] == phrase), None) if stmt.terminator and not close else None
        boundary = None
        if opener:
            block = add(f"block-{i:06d}", "block_candidate", opener.opener,
                        stack[-1][1]["id"] if stack else None, stmt.span, sid, "unclosed",
                        opener_statement_id=sid, closer_statement_id=None,
                        rule=asdict(opener))
            stack.append((opener, block, stmt.span))
            boundary = "opener"
        elif close:
            if stack and stack[-1][0] == close:
                boundary = "closer"
            else:
                boundary = "unpaired_closer"
                # Standalone END may be an ordinary program terminator. Only
                # diagnose incompatible closers inside an active block candidate.
                if stack:
                    diagnostics.append(ParseDiagnostic("HIERARCHY_MISMATCHED_CLOSER", severity,
                        f"Configured closer {close.closer!r} does not match active block {stack[-1][0].opener!r}; no block was closed",
                        stmt.span, "hierarchy"))
        add(sid, "statement", stmt.head_candidate or "Statement",
            stack[-1][1]["id"] if stack else None, stmt.span, sid, "structural_only",
            boundary_role=boundary)

        # Preorder traversal with explicit frames, not recursion. Every significant
        # token (including group delimiters and terminators) has its own exact span.
        pending = [(stmt.terminator, sid)] if stmt.terminator else []
        pending.extend((item, sid) for item in reversed(stmt.elements))
        sequence = 0
        while pending:
            item, parent = pending.pop()
            if isinstance(item, TokenNode):
                item = item.token
            if isinstance(item, Token):
                if item.kind in _TRIVIA:
                    continue
                sequence += 1
                add(f"syntax-{i:06d}-{sequence:06d}", "token", item.lexeme,
                    parent, item.span, sid, "lexical", token_kind=item.kind.value)
            elif isinstance(item, GroupNode):
                sequence += 1
                gid = f"syntax-{i:06d}-{sequence:06d}"
                add(gid, "punctuation_group", item.opener.lexeme + (item.closer.lexeme if item.closer else " …"),
                    parent, item.span, sid, "paired" if item.closer else "unclosed")
                if item.closer:
                    pending.append((item.closer, gid))
                pending.extend((child, gid) for child in reversed(item.children))
                pending.append((item.opener, gid))
        if boundary == "closer":
            _, block, opening_span = stack.pop()
            block["span"] = asdict(SourceSpan(opening_span.start, stmt.span.end))
            block["status"] = "paired"
            block["closer_statement_id"] = sid

    # Recover open blocks to the end of the last statement without inventing a
    # closing statement or including unrelated trailing trivia.
    while stack:
        rule, block, opening_span = stack.pop()
        block["span"] = asdict(SourceSpan(opening_span.start, parsed.statements[-1].span.end))
        diagnostics.append(ParseDiagnostic("HIERARCHY_UNCLOSED_BLOCK", severity,
            f"Configured block {rule.opener!r} has no matching {rule.closer!r}", opening_span, "hierarchy"))
    return SyntaxHierarchy(tuple(nodes), tuple(diagnostics))
