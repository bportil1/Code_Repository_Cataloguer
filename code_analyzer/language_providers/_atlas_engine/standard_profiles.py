"""Versioned standard targets, not certificates of language conformance.

References below refer to IEEE Std 716-1989, C/ATLAS Test Language, supplied
as a local 572-page copy. No standard text or PDF is bundled. New revisions
must have independently reviewed profiles; do not alias them to this one.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from types import MappingProxyType

from .ast import TokenNode
from .lexer import LexerConfig
from .tokens import TokenKind, SourceSpan

IEEE_716_1989 = "ieee-716-1989"


@dataclass(frozen=True)
class StandardProfile:
    profile_id: str
    reference: str
    revision: int
    terminators: tuple[str, ...]

    def lexer_config(self):
        return LexerConfig(doubled_quote_escape=False, standard_profile=self.profile_id)

    def metadata(self):
        return {"id": self.profile_id, "reference": self.reference,
                "profile_revision": self.revision,
                "status": "partial_standard_target_not_conformance",
                "precedence_reference": "§2.2",
                "precedence": ["formal syntax", "rules and descriptions",
                               "syntax diagrams", "notes and examples"],
                "limitations": ["Partial standard lexer; fixed-field layout, commentary and basic literals supported; contextual lexical constraints and formal statement productions pending",
                                "Malformed headers are retained for recovery with diagnostics; no grammar conformance is asserted. Outer delimiter shape and pairing are checked; body productions and contextual name constraints remain pending",
                                "Partial procedure and IF/WHILE/FOR envelope pairing; expression, parameter and step-target resolution pending",
                                "Partial declaration envelopes and source-local scope evidence; type validation and full reference resolution pending",
                                "Partial signal, timing and macro envelopes; payload grammar, timing body restrictions and hardware behavior remain unverified",
                                "Partial grammar-informed syntax tree; full productions and semantic validation pending; partial candidate flow and local dependencies, unresolved step and call transfers",
                                "Reviewed-group explicit GLOBAL/EXTERNAL identity candidates; module inclusion, type and signature compatibility remain unverified"]}


STANDARD_PROFILES = MappingProxyType({
    IEEE_716_1989: StandardProfile(IEEE_716_1989, "IEEE Std 716-1989, C/ATLAS Test Language", 10, ("$",)),
})

# Initial section-level inventory from the standard's contents (PDF pages 10–16)
# and reviewed introductory/structural pages. This is NOT a production inventory.
_1989_INVENTORY = (
    ("statement_boundaries", "3.2, 15, 18.4–18.5", "partial_fixed_fields_and_terminator"),
    ("program_identity", "3.1, 4.1, 18.3", "partial_outer_delimiter_shape_and_pairing"),
    ("comments_and_literals", "3.2.1, 15, 18.5", "partial_commentary_and_literal_tokens"),
    ("fixed_fields_and_flags", "15.3, 18.5.4.3", "partial_lexical_layout"),
    ("numeric_and_character_literals", "15.2, 15.10, 18.5.4.1–18.5.4.2", "partial_lexical_forms"),
    ("declarations", "6.1–6.3, 15.5, 18.4.4.2", "partial_declaration_envelopes_scope_and_named_type_evidence"),
    ("procedures_and_groups", "6.7, 18.3–18.4", "partial_procedure_envelopes"),
    ("stimulus_and_signals", "6.6, 11, 16–17, 18.4.4.6", "partial_signal_operation_envelopes"),
    ("measurements_and_units", "11, 14–17", "pending"),
    ("limits_and_evaluation", "8, 14", "pending"),
    ("equipment_resources", "6.8, 11, 14", "pending"),
    ("connection_and_setup", "11, 14.18–14.19", "pending"),
    ("control_flow", "10, 12.8, 18.3–18.4", "partial_standard_candidate_cfg_and_transfer_evidence"),
    ("timing", "12, 18.4.4.7", "partial_timer_and_do_envelopes"),
    ("macro_statements", "13, 18.4.4.8", "partial_exchange_and_update_envelopes"),
    ("vendor_extensions", "2.3.1", "pending_dialect_evidence"),
)


def standard_inventory(profile_id: str):
    if profile_id != IEEE_716_1989:
        raise ValueError("No grammar inventory for selected standard profile")
    return [{"family": family, "status": status, "source_evidence": {
        "reference": STANDARD_PROFILES[profile_id].reference, "sections": sections,
        "basis": "section_inventory_not_production_validation"}}
        for family, sections, status in _1989_INVENTORY]


_TRIVIA = {TokenKind.WHITESPACE, TokenKind.NEWLINE, TokenKind.COMMENT, TokenKind.FLAG}
_BOUNDARIES = {
    ("BEGIN", ",", "ATLAS", "PROGRAM"): ("program_open", "4.1.1"),
    ("TERMINATE", ",", "ATLAS", "PROGRAM"): ("program_close", "4.1.2"),
    ("BEGIN", ",", "ATLAS", "MODULE"): ("module_open", "4.1.3"),
    ("TERMINATE", ",", "ATLAS", "MODULE"): ("module_close", "4.1.4"),
}


def boundary_observations(parsed, profile_id: str):
    """Recognize a limited set of §4 heads in recoverable token envelopes.

    Only top-level tokens with a numeric prefix (or no prefix) are inspected.
    This deliberately does not validate fixed fields, names, pairing, comments,
    placement or the remainder of a production. No generic BEGIN/END pairing or other dialect is substituted.
    """
    if profile_id != IEEE_716_1989:
        raise ValueError("No boundary recognizer for selected standard profile")
    observations = []
    for i, statement in enumerate(parsed.statements, 1):
        if statement.terminator is None or statement.terminator.lexeme != "$":
            continue
        items = (item for item in statement.elements if not isinstance(item, TokenNode)
                 or item.token.kind not in _TRIVIA)
        first = next(items, None)
        if isinstance(first, TokenNode) and first.token.kind == TokenKind.NUMBER:
            first = next(items, None)
        if first is None:
            continue
        head = [first, next(items, None), next(items, None), next(items, None)]
        kinds = (TokenKind.IDENTIFIER, TokenKind.PUNCTUATION,
                 TokenKind.IDENTIFIER, TokenKind.IDENTIFIER)
        if not all(isinstance(item, TokenNode) and item.token.kind == kind
                   for item, kind in zip(head, kinds)):
            continue
        match = _BOUNDARIES.get(tuple(item.token.lexeme.upper() for item in head))
        if match:
            role, section = match
            observations.append({"statement_id": f"stmt-{i:06d}", "role": role,
                                 "section": section, "status": "head_candidate_only",
                                 "span": asdict(SourceSpan(head[0].token.span.start,
                                                           head[-1].token.span.end))})
    return observations
