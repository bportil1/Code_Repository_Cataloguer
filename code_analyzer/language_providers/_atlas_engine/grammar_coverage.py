"""Explicit grammar coverage: only generic statement envelopes are implemented."""

from __future__ import annotations

from typing import Any
from collections import Counter

_GRAMMAR_FAMILIES = (
    "program_identity",
    "statement_boundaries",
    "comments_and_literals",
    "declarations",
    "procedures_and_groups",
    "stimulus_and_signals",
    "measurements_and_units",
    "limits_and_evaluation",
    "equipment_resources",
    "connection_and_setup",
    "control_flow",
    "vendor_extensions",
)


def grammar_register() -> list[dict[str, Any]]:
    """Describe conservative syntax capabilities without claiming ATLAS validity."""
    return [
        {
            "family": name,
            "status": (
                "structural_envelope_only" if name == "statement_boundaries" else (
                    "generic_tokenization_only" if name == "comments_and_literals"
                    else "not_implemented"
                )
            ),
            "source_evidence": None,
        }
        for name in _GRAMMAR_FAMILIES
    ]


def structural_coverage(parsed, candidates) -> dict[str, Any]:
    """Observed structural evidence, not coverage of a validated ATLAS grammar.

    Only lexical punctuation/operator tokens count as delimiter evidence;
    quoted strings and configured comments never contribute. Count all records.
    """
    from .ast import GroupNode, TokenNode
    from .tokens import TokenKind

    delimiters = Counter()
    heads = Counter()
    groups = Counter()
    for statement in parsed.statements:
        if statement.head_candidate is not None:
            heads[statement.head_candidate.upper()] += 1
        if statement.terminator is not None:
            delimiters[statement.terminator.lexeme] += 1
        stack = list(statement.elements)
        while stack:
            item = stack.pop()
            if isinstance(item, GroupNode):
                groups["complete" if item.closer is not None else "incomplete"] += 1
                stack.extend(item.children)
            elif isinstance(item, TokenNode):
                token = item.token
                if (token.kind in (TokenKind.PUNCTUATION, TokenKind.OPERATOR)
                        and token.lexeme in ("$", ";")):
                    delimiters[token.lexeme] += 1
    terminated = sum(s.terminator is not None for s in parsed.statements)
    total = len(parsed.statements)
    return {
        "basis": "observed_structural_evidence_not_grammar_compliance",
        "statement_count": total,
        "terminated_statement_count": terminated,
        "unterminated_statement_count": total - terminated,
        "termination_fraction": terminated / total if total else None,
        "configured_terminators": list(parsed.terminators),
        "observed_delimiter_tokens": dict(sorted(delimiters.items())),
        "unconfigured_delimiter_tokens": {k: v for k, v in sorted(delimiters.items())
                                           if k not in parsed.terminators},
        "statement_heads": dict(sorted(heads.items())),
        "statements_without_head_candidate": total - sum(heads.values()),
        "operation_candidate_count": len(candidates),
        "operation_candidates_by_family": dict(sorted(Counter(c.family for c in candidates).items())),
        "complete_punctuation_groups": groups["complete"],
        "incomplete_punctuation_groups": groups["incomplete"],
        "diagnostics_by_code": dict(sorted(Counter(d.code for d in parsed.diagnostics).items())),
        "grammar_validated_statement_count": 0,
        "grammar_validated": False,
    }
