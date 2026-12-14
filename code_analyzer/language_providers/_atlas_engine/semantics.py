"""ATLAS-1.5: candidate-only, file-local symbol, scope and reference index.

No ATLAS declaration, lexical name match, or resource reference in this
module is grammar validated. No link denotes execution, causality, equipment
wiring or a confirmed program dependency. Declarations require an explicitly
configured heading: without a dialect profile, the symbol table is empty.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .ast import ParseDiagnostic
from .hierarchy import SyntaxHierarchy, build_hierarchy
from .lexer import LexerConfig
from .operations import (
    ExtractionConfig, OperationExtractionResult, _flatten, _has_diagnostics,
    _significant, extract_file, extract_source,
)
from .parser import ParseConfig
from .reconnaissance import DEFAULT_MAX_BYTES
from .tokens import SourceSpan, TokenKind

SYMBOL_SCHEMA = "code-analyzer.atlas.symbol-candidates@1"
_SYMBOL_KINDS = frozenset({"variable", "resource", "procedure", "test", "label"})
FILE_SCOPE_ID = "file-scope"
# Explicitly selected illustrative vocabulary; not an IEEE/vendor grammar.
CANDIDATE_DECLARATIONS = (("variable", "DECLARE"), ("variable", "DECLARE VARIABLE"),
                          ("procedure", "PROCEDURE"), ("test", "TEST"),
                          ("label", "LABEL"), ("resource", "DECLARE RESOURCE"))
CANDIDATE_REFERENCES = (("procedure", "CALL"), ("test", "RUN TEST"),
                        ("label", "GOTO"), ("label", "GO TO"),
                        ("resource", "USING"))


def _phrase(spelling: str) -> tuple[str, ...]:
    if not isinstance(spelling, str) or not spelling.split() or not all(w.isidentifier() for w in spelling.split()):
        raise ValueError("Symbol rule phrases must contain identifier words")
    return tuple(w.casefold() for w in spelling.split())


def _validate_rules(rules: tuple[tuple[str, str], ...], label: str) -> None:
    mapping: dict[str, str] = {}
    for kind, spelling in rules:
        if kind not in _SYMBOL_KINDS:
            raise ValueError(f"{label} kind must be one of {', '.join(sorted(_SYMBOL_KINDS))}: {kind!r}")
        folded = " ".join(_phrase(spelling))
        if folded in mapping and mapping[folded] != kind:
            raise ValueError(f"conflicting {label} head {spelling!r}")
        mapping[folded] = kind


@dataclass(frozen=True)
class SymbolConfig:
    """Opt-in lexical conventions, not an inferred ATLAS dialect.

    Each (kind, phrase) rule recognizes an immediate name, optionally after
    a comma. Longest matching phrases win; numeric names are accepted only
    for label rules. Heading matching is case-insensitive, independently of
    the name comparison policy. Nearest candidate scope is an explicit
    structural convention, not an assertion about language visibility.
    """

    declaration_heads: tuple[tuple[str, str], ...] = ()
    reference_introducers: tuple[tuple[str, str], ...] = ()
    resource_hints: bool = True
    lexical_name_matches: bool = True
    case_sensitive: bool = False
    scope_policy: str = "file"

    def __post_init__(self) -> None:
        _validate_rules(self.declaration_heads, "declaration")
        _validate_rules(self.reference_introducers, "reference")
        if self.scope_policy not in ("file", "nearest_candidate"):
            raise ValueError("scope_policy must be file or nearest_candidate")
        decls = {_phrase(spelling) for _, spelling in self.declaration_heads}
        refs = {_phrase(spelling) for _, spelling in self.reference_introducers}
        if decls & refs:
            raise ValueError("a head cannot be both a declaration and reference introducer")

    def normalized(self, name: str) -> str:
        return name if self.case_sensitive else name.casefold()

    def declarations(self) -> dict[str, str]:
        return {" ".join(_phrase(head)): kind for kind, head in self.declaration_heads}

    def references(self) -> dict[str, str]:
        return {" ".join(_phrase(head)): kind for kind, head in self.reference_introducers}

    def to_dict(self) -> dict[str, Any]:
        return {"declaration_heads": [{"kind": k, "head": h} for k, h in self.declaration_heads],
                "reference_introducers": [{"kind": k, "head": h} for k, h in self.reference_introducers],
                "resource_hints": self.resource_hints, "lexical_name_matches": self.lexical_name_matches,
                "case_sensitive": self.case_sensitive, "scope_policy": self.scope_policy}


@dataclass(frozen=True)
class SymbolCandidate:
    symbol_id: str
    statement_id: str
    kind: str
    name: str
    span: SourceSpan
    declaration_head: str
    has_source_diagnostics: bool
    recognition: str = "opt_in_declaration_head_followed_by_identifier"
    semantic_status: str = "unverified"
    scope_id: str = FILE_SCOPE_ID
    body_scope_id: str | None = None
    normalized_name: str = ""
    declaration_head_span: SourceSpan | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ReferenceCandidate:
    reference_id: str
    statement_id: str
    name: str
    kind_hint: str | None
    span: SourceSpan
    recognition: str
    resolution: str
    target_symbol_ids: tuple[str, ...]
    semantic_status: str = "unverified"
    scope_id: str = FILE_SCOPE_ID
    normalized_name: str = ""
    introducer: str | None = None
    introducer_span: SourceSpan | None = None
    resolution_basis: str = "file_local_candidate_name"
    file_candidate_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CandidateRelationship:
    reference_id: str
    source_statement_id: str
    target_symbol_id: str
    relationship: str = "candidate_lexical_reference"
    semantic_status: str = "unverified"
    execution_semantics: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SymbolIndexResult:
    extraction: OperationExtractionResult
    config: SymbolConfig
    symbols: tuple[SymbolCandidate, ...]
    references: tuple[ReferenceCandidate, ...]
    relationships: tuple[CandidateRelationship, ...]
    diagnostics: tuple[ParseDiagnostic, ...]
    scopes: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        parsed = self.extraction.parsed
        return {
            "schema": SYMBOL_SCHEMA,
            "source_name": parsed.source_name,
            "encoding_candidate": parsed.encoding_candidate,
            "configuration": self.config.to_dict(),
            "scopes": list(self.scopes),
            "symbols": [s.to_dict() for s in self.symbols],
            "references": [r.to_dict() for r in self.references],
            "relationships": [r.to_dict() for r in self.relationships],
            "unclassified_statement_ids": list(self.extraction.unclassified_statement_ids),
            "source_order_links": self.extraction.to_dict()["source_order_links"],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": {
                "statement_count": len(parsed.statements),
                "candidate_scope_count": len(self.scopes),
                "symbol_candidate_count": len(self.symbols),
                "reference_candidate_count": len(self.references),
                "unique_name_match_count": sum(r.resolution == "unique_candidate" for r in self.references),
                "unresolved_reference_count": sum(r.resolution == "unresolved" for r in self.references),
                "ambiguous_reference_count": sum(r.resolution == "ambiguous" for r in self.references),
                "candidate_relationship_count": len(self.relationships),
                "grammar_validated_count": 0,
                "semantic_verified_count": 0,
                "error_count": sum(d.severity == "error" for d in self.diagnostics),
                "warning_count": sum(d.severity == "warning" for d in self.diagnostics),
            },
        }


def _rule_index(mapping: dict[str, str]):
    by_first = {}
    for phrase, kind in mapping.items():
        words = tuple(phrase.split())
        by_first.setdefault(words[0], []).append((words, kind))
    for choices in by_first.values():
        choices.sort(key=lambda rule: (-len(rule[0]), rule[0]))
    return by_first


def _match(tokens, start, rules):
    if start >= len(tokens) or tokens[start].kind != TokenKind.IDENTIFIER:
        return None
    for phrase, kind in rules.get(tokens[start].lexeme.casefold(), ()):
        segment = tokens[start:start+len(phrase)]
        if len(segment) == len(phrase) and all(t.kind == TokenKind.IDENTIFIER and t.lexeme.casefold() == word
                                             for t, word in zip(segment, phrase)):
            return len(phrase), kind
    return None


def _name_after(tokens, end, kind):
    pos = end
    if pos < len(tokens) and tokens[pos].lexeme == ",":
        pos += 1
    if pos < len(tokens) and (tokens[pos].kind == TokenKind.IDENTIFIER or
                              (kind == "label" and tokens[pos].kind == TokenKind.NUMBER)):
        return pos
    return None


def _scopes(hierarchy):
    scopes = [{"id": FILE_SCOPE_ID, "parent_id": None, "kind": "file_candidate_scope",
               "status": "structural_only", "semantic_status": "unverified"}]
    statement_scopes = {}
    for node in hierarchy.nodes:
        if node["kind"] == "block_candidate":
            scopes.append({"id": node["id"], "parent_id": node["parent_id"] or FILE_SCOPE_ID,
                           "kind": "block_candidate_scope", "status": node["status"],
                           "span": node["span"], "rule": node["rule"],
                           "opener_statement_id": node["opener_statement_id"],
                           "closer_statement_id": node["closer_statement_id"], "semantic_status": "unverified"})
        elif node["kind"] == "statement":
            statement_scopes[node["id"]] = (node["parent_id"] or FILE_SCOPE_ID, node.get("boundary_role"))
    return scopes, statement_scopes


def index_symbols(
    extraction: OperationExtractionResult, *, config: SymbolConfig | None = None,
    hierarchy: SyntaxHierarchy | None = None,
) -> SymbolIndexResult:
    """Recognize explicit phrases and candidate block membership, not grammar or execution."""
    options = config or SymbolConfig()
    decl_heads = _rule_index(options.declarations())
    ref_heads = _rule_index(options.references())
    parsed = extraction.parsed
    if hierarchy is None:
        hierarchy = build_hierarchy(parsed)
    scopes, statement_scopes = _scopes(hierarchy)
    parents = {scope["id"]: scope["parent_id"] for scope in scopes}
    statement_tokens = []
    symbols = []
    diagnostics = list(parsed.diagnostics)
    declaration_statements = set()
    reserved = {}  # statement-local token positions excluded from incidental lexical matching
    severity = "error" if parsed.strict else "warning"

    for i, statement in enumerate(parsed.statements, 1):
        sid = f"stmt-{i:06d}"
        tokens = _significant(_flatten(statement.elements))
        statement_tokens.append(tokens)
        start = 1 if statement.numeric_prefix_candidate is not None else 0
        excluded = reserved.setdefault(sid, set(range(min(start+1, len(tokens)))))
        matched = _match(tokens, start, decl_heads)
        if not matched:
            continue
        declaration_statements.add(sid)
        length, kind = matched
        end = start + length
        excluded.update(range(start, end))
        head_span = SourceSpan(tokens[start].span.start, tokens[end-1].span.end)
        pos = _name_after(tokens, end, kind)
        if pos is None:
            diagnostics.append(ParseDiagnostic("SYMBOL_MISSING_IDENTIFIER", severity,
                "configured candidate declaration has no immediate name", head_span, "symbol_index"))
            continue
        excluded.add(pos)
        named = tokens[pos]
        scope, boundary = statement_scopes[sid]
        # Explicit convention: a declaration on a block opener belongs to its
        # enclosing candidate scope; the opened block is its candidate body.
        body = scope if boundary == "opener" else None
        symbols.append(SymbolCandidate(symbol_id=f"sym-{len(symbols)+1:06d}", statement_id=sid,
            kind=kind, name=named.lexeme, span=named.span,
            declaration_head=" ".join(t.lexeme for t in tokens[start:end]),
            has_source_diagnostics=_has_diagnostics(statement, parsed),
            scope_id=parents[scope] if body else scope, body_scope_id=body,
            normalized_name=options.normalized(named.lexeme), declaration_head_span=head_span,
            recognition=("opt_in_declaration_head_followed_by_numeric_label_candidate"
                         if named.kind == TokenKind.NUMBER else "opt_in_declaration_head_followed_by_identifier")))

    by_name = {}
    by_scope = {}
    for symbol in symbols:
        by_name.setdefault(symbol.normalized_name, []).append(symbol)
        by_scope.setdefault((symbol.scope_id, symbol.normalized_name), []).append(symbol)
    duplicates = by_name if options.scope_policy == "file" else by_scope
    for group in duplicates.values():
        if len(group) > 1:
            diagnostics.append(ParseDiagnostic("SYMBOL_DUPLICATE_CANDIDATES", "warning",
                f"{len(group)} candidate declarations share name {group[0].name!r}; actual identity is unverified",
                group[-1].span, "symbol_index"))

    resource_offsets = set()
    if options.resource_hints:
        for operation in extraction.candidates:
            for res in operation.resources:
                resource_offsets.add((operation.statement_id, res.span.end.offset, res.reference_text))

    references = []
    links = []
    for i, tokens in enumerate(statement_tokens, 1):
        sid = f"stmt-{i:06d}"
        scope, _ = statement_scopes[sid]
        excluded = reserved[sid]
        explicit = {}
        j = 0
        while j < len(tokens):
            # The statement head may be a reference introducer; declaration
            # phrase/name tokens must never also introduce references.
            if j in excluded and (sid in declaration_statements or j != (1 if parsed.statements[i-1].numeric_prefix_candidate is not None else 0)):
                j += 1
                continue
            matched = _match(tokens, j, ref_heads)
            if not matched:
                j += 1
                continue
            length, kind = matched
            end = j + length
            # A configured reference phrase cannot consume declaration tokens.
            if any(k in excluded for k in range(j+1, end)):
                j += 1
                continue
            intro = " ".join(t.lexeme for t in tokens[j:end])
            intro_span = SourceSpan(tokens[j].span.start, tokens[end-1].span.end)
            excluded.update(range(j, end))
            pos = _name_after(tokens, end, kind)
            if pos is None or pos in excluded:
                diagnostics.append(ParseDiagnostic("REFERENCE_MISSING_NAME", severity,
                    "configured candidate reference has no immediate name", intro_span, "symbol_index"))
                j = end
                continue
            explicit[pos] = (kind, intro, intro_span)
            excluded.add(pos)
            j = pos + 1
        for j, token in enumerate(tokens):
            kind = intro = intro_span = None
            if j in explicit:
                kind, intro, intro_span = explicit[j]
                recognition = "opt_in_reference_introducer"
            elif j in excluded or token.kind != TokenKind.IDENTIFIER:
                continue
            elif (sid, token.span.end.offset, token.lexeme) in resource_offsets:
                kind = "resource"
                recognition = "operation_resource_hint"
            elif options.lexical_name_matches and options.normalized(token.lexeme) in by_name:
                recognition = "lexical_match_to_candidate_declaration"
            else:
                continue
            name = options.normalized(token.lexeme)
            def typed(items):
                return [s for s in items if kind is None or s.kind == kind]
            all_matches = typed(by_name.get(name, []))
            matches = all_matches
            basis = "file_local_candidate_name"
            if options.scope_policy == "nearest_candidate":
                basis = "nearest_structural_candidate_scope"
                matches = []
                current = scope
                while current is not None:
                    matches = typed(by_scope.get((current, name), []))
                    if matches:
                        break
                    current = parents[current]
            resolution = "unresolved" if not matches else "unique_candidate" if len(matches) == 1 else "ambiguous"
            targets = tuple(s.symbol_id for s in matches)
            ref = ReferenceCandidate(reference_id=f"ref-{len(references)+1:06d}", statement_id=sid,
                name=token.lexeme, kind_hint=kind, span=token.span, recognition=recognition,
                resolution=resolution, target_symbol_ids=targets, scope_id=scope, normalized_name=name,
                introducer=intro, introducer_span=intro_span, resolution_basis=basis,
                file_candidate_ids=tuple(s.symbol_id for s in all_matches))
            references.append(ref)
            if resolution == "unique_candidate":
                links.append(CandidateRelationship(ref.reference_id, sid, targets[0]))
    return SymbolIndexResult(extraction, options, tuple(symbols), tuple(references), tuple(links),
                             tuple(diagnostics), tuple(scopes))


def index_source(
    source: str, *, source_name: str = "<memory>",
    symbol_config: SymbolConfig | None = None,
    extraction_config: ExtractionConfig | None = None,
    parse_config: ParseConfig | None = None, lexer_config: LexerConfig | None = None,
) -> SymbolIndexResult:
    return index_symbols(
        extract_source(source, source_name=source_name, extraction_config=extraction_config,
                       parse_config=parse_config, lexer_config=lexer_config),
        config=symbol_config,
    )


def index_file(
    path: Path, *, symbol_config: SymbolConfig | None = None,
    extraction_config: ExtractionConfig | None = None,
    parse_config: ParseConfig | None = None, lexer_config: LexerConfig | None = None,
    max_bytes: int | None = DEFAULT_MAX_BYTES,
) -> SymbolIndexResult:
    return index_symbols(
        extract_file(path, extraction_config=extraction_config, parse_config=parse_config,
                     lexer_config=lexer_config, max_bytes=max_bytes), config=symbol_config,
    )
