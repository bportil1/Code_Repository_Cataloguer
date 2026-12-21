"""Versioned standard targets, not certificates of language conformance.

References below refer to IEEE Std 716-1989, C/ATLAS Test Language, supplied
as a local 572-page copy. No standard text or PDF is bundled. New revisions
must have independently reviewed profiles; do not alias them to this one.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from types import MappingProxyType
from typing import Protocol

from .ast import TokenNode
from .lexer import LexerConfig
from .tokens import TokenKind, SourceSpan

IEEE_716_1989 = "ieee-716-1989"
IEEE_716_1995 = "ieee-716-1995"

from .standard_716_1995 import IEEE1995Backend


class StandardBackend(Protocol):
    """Trusted, in-tree edition adapter; never loaded from user input.

    Every executable edition must provide its own hooks. Sharing a hook is an
    explicit developer choice, not an implicit fallback to a different edition.
    """
    def metadata(self, profile): ...
    def scanner(self, source, options): ...
    def inventory(self, profile_id): ...
    def details(self, parsed, profile_id): ...
    def project_syntax(self, lexical, evidence): ...
    def graph_evidence(self, evidence): ...
    def flow(self, artifact, source_revision): ...
    def group_policy(self) -> str:
        """Return the edition-specific policy ID or `disabled`."""
        ...
    def resolve_group(self, files, *, complete): ...


class _IEEE1989Backend:
    def metadata(self, profile):
        return {"id": profile.profile_id, "reference": profile.reference,
                "profile_revision": profile.revision,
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

    def scanner(self, source, options):
        from .lexer_716_1989 import Standard1989Scanner
        return Standard1989Scanner(source, options)

    def inventory(self, profile_id):
        return _inventory_1989(profile_id)

    def details(self, parsed, profile_id):
        from .grammar_716_1989 import inspect_outer_grammar
        from .control_716_1989 import inspect_control_grammar
        from .symbols_716_1989 import inspect_declarations
        from .operations_716_1989 import inspect_operations
        from .transfers_716_1989 import inspect_transfers
        from .coverage_716_1989 import coverage_ledger
        outer, diagnostics = inspect_outer_grammar(parsed)
        control, control_diagnostics = inspect_control_grammar(parsed, outer)
        symbols, symbol_diagnostics = inspect_declarations(parsed, outer, control)
        operations, operation_diagnostics = inspect_operations(parsed, control)
        transfers = inspect_transfers(parsed, control, symbols, (*parsed.diagnostics, *diagnostics, *control_diagnostics, *symbol_diagnostics, *operation_diagnostics))
        return {"standard_coverage_ledger": coverage_ledger(), "standard_transfer_evidence": transfers,
                "standard_boundary_observations": boundary_observations(parsed, profile_id),
                "standard_outer_grammar": outer, "standard_control_grammar": control,
                "standard_symbol_evidence": symbols, "standard_operation_evidence": operations}, (*diagnostics, *control_diagnostics, *symbol_diagnostics, *operation_diagnostics)

    def project_syntax(self, lexical, evidence):
        from .syntax_716_1989 import project_standard_syntax
        return project_standard_syntax(lexical, evidence)

    def graph_evidence(self, evidence):
        return evidence['standard_symbol_evidence']['symbols'], evidence['standard_transfer_evidence']['dependencies']

    def flow(self, artifact, source_revision):
        from ..atlas_standard_flow import build_standard_flow
        return build_standard_flow(artifact, source_revision=source_revision)

    def group_policy(self):
        from ...atlas_standard_group import POLICY
        return POLICY

    def resolve_group(self, files, *, complete):
        from ...atlas_standard_group import resolve_standard_group
        return resolve_standard_group(files, complete=complete)


@dataclass(frozen=True)
class StandardProfile:
    profile_id: str
    reference: str
    revision: int
    terminators: tuple[str, ...]
    display_name: str
    backend: StandardBackend

    def lexer_config(self):
        return LexerConfig(doubled_quote_escape=False, standard_profile=self.profile_id)

    def metadata(self):
        return self.backend.metadata(self)


STANDARD_PROFILES = MappingProxyType({
    IEEE_716_1995: StandardProfile(IEEE_716_1995, "IEEE Std 716-1995, C/ATLAS Test Language", 1, ("$",),
                                   "IEEE 716-1995 — lexical bootstrap", IEEE1995Backend()),
    IEEE_716_1989: StandardProfile(IEEE_716_1989, "IEEE Std 716-1989, C/ATLAS Test Language", 11, ("$",),
                                   "IEEE 716-1989 — partial standard profile", _IEEE1989Backend()),
})

# Research targets only: no grammar, executable adapter or implied compatibility.
# A future edition requires an authoritative specification and reviewed fixtures.
_PLANNED = (
    ("ieee-716-1985", "IEEE 716-1985"),
    ("ieee-416-1984", "IEEE 416-1984"),
)


def require_standard_profile(profile_id: str) -> StandardProfile:
    if not isinstance(profile_id, str) or profile_id not in STANDARD_PROFILES:
        if isinstance(profile_id, str) and any(profile_id == pid for pid, _ in _PLANNED):
            raise ValueError("ATLAS standard profile is planned, not implemented: " + profile_id)
        raise ValueError("Unknown ATLAS standard profile")
    return STANDARD_PROFILES[profile_id]


def standard_catalog():
    """Fresh JSON-safe discovery data; planned targets are never executable."""
    return {"schema": "code-analyzer.atlas.standard-profiles@1",
            "profiles": [dict(p.metadata(), label=p.display_name, selectable=True)
                         for p in STANDARD_PROFILES.values()],
            "planned": [{"id": pid, "label": label, "status": "not_implemented", "selectable": False}
                        for pid, label in _PLANNED if pid not in STANDARD_PROFILES]}


def standard_inventory(profile_id: str):
    profile = require_standard_profile(profile_id)
    return profile.backend.inventory(profile_id)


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


def _inventory_1989(profile_id: str):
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
