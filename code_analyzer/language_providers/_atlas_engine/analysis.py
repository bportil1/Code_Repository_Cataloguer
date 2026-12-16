"""ATLAS-1.6 local analysis API: consolidated *candidate* graph and inventory.

The graph captures source order and provisional lexical associations only.
Neither adjacent statements nor lexical references imply execution ordering,
hardware connectivity, causal relations, or validated IEEE 716 semantics.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from .ast import StatementNode
from .lexer import LexerConfig
from .flow_config import FlowConfig
from .hierarchy import BlockRule, DEFAULT_BLOCK_RULES, SyntaxHierarchy, build_hierarchy, validate_block_rules
from .grammar_coverage import grammar_register, structural_coverage
from .operations import ExtractionConfig, extract_source, extract_file, _flatten, _significant
from .parser import ParseConfig
from .reconnaissance import DEFAULT_MAX_BYTES
from .semantics import SymbolConfig, SymbolIndexResult, index_symbols
from .standard_profiles import STANDARD_PROFILES, standard_inventory, boundary_observations, IEEE_716_1989
from .grammar_716_1989 import inspect_outer_grammar
from .control_716_1989 import inspect_control_grammar
from .symbols_716_1989 import inspect_declarations
from .operations_716_1989 import inspect_operations
from .syntax_716_1989 import project_standard_syntax
from .transfers_716_1989 import inspect_transfers
from .coverage_716_1989 import coverage_ledger

ANALYSIS_SCHEMA = "code-analyzer.atlas.analysis@1"


@dataclass(frozen=True)
class AnalysisConfig:
    """Compose existing opt-in heuristics without changing their semantics."""

    lexer: LexerConfig = field(default_factory=LexerConfig)
    parser: ParseConfig = field(default_factory=ParseConfig)
    extraction: ExtractionConfig = field(default_factory=ExtractionConfig)
    symbols: SymbolConfig = field(default_factory=SymbolConfig)

    block_rules: tuple[BlockRule, ...] = DEFAULT_BLOCK_RULES
    control_flow: FlowConfig | None = None
    standard_profile: str | None = None

    def __post_init__(self) -> None:
        self.parser.validate_lexer(self.lexer)
        validate_block_rules(self.block_rules)
        if self.standard_profile is None and self.lexer.standard_profile is not None:
            raise ValueError("Standard lexer requires matching analysis profile")
        if self.standard_profile is not None:
            profile = STANDARD_PROFILES.get(self.standard_profile)
            if profile is None:
                raise ValueError("Unknown ATLAS standard profile")
            if (self.parser.terminators != profile.terminators or self.lexer != profile.lexer_config()
                    or self.block_rules or self.symbols != SymbolConfig()
                    or self.control_flow is not None or self.extraction != ExtractionConfig()):
                raise ValueError("Standard profile cannot be combined with generic rule overrides")

    def lexical_configuration(self) -> dict[str, Any]:
        """Effective rules shared by analysis and corpus validation artifacts."""
        lexical = asdict(self.lexer)
        if self.lexer.standard_profile is None:
            lexical.pop("standard_profile")  # preserve generic artifact contract
        return {"parser": {"terminators": list(self.parser.terminators), "strict": self.parser.strict},
                "lexer": _json_safe(lexical),
                **({"standard_profile": STANDARD_PROFILES[self.standard_profile].metadata()}
                   if self.standard_profile is not None else {})}


@dataclass(frozen=True)
class GraphNode:
    id: str
    kind: str
    statement_id: str | None
    name: str | None
    span: dict[str, Any]
    semantic_status: str = "unverified"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GraphEdge:
    id: str
    source: str
    target: str
    relationship: str
    evidence: str
    execution_semantics: str = "unknown"
    semantic_status: str = "unverified"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AnalysisResult:
    """All views come from a single parse, preserving stable source offsets."""

    indexed: SymbolIndexResult
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    config: AnalysisConfig = field(default_factory=AnalysisConfig)

    syntax_hierarchy: SyntaxHierarchy | None = None

    @property
    def hierarchy(self) -> SyntaxHierarchy:
        return self.hierarchy_for(self.standard_details()[0])

    def hierarchy_for(self, evidence):
        lexical = self.syntax_hierarchy if self.syntax_hierarchy is not None else build_hierarchy(self.parsed, self.config.block_rules)
        return project_standard_syntax(lexical, evidence) if self.config.standard_profile == IEEE_716_1989 else lexical

    @property
    def parsed(self):
        return self.indexed.extraction.parsed

    def statement_at_line(self, line: int) -> tuple[tuple[str, StatementNode], ...]:
        """Find statements intersecting a 1-based source line, including multiline ones."""
        if line < 1:
            raise ValueError("line must be >= 1")
        # Source envelopes can begin with inter-statement whitespace. For a
        # line-based search use meaningful token spans, not leading trivia.
        found: list[tuple[str, StatementNode]] = []
        for i, statement in enumerate(self.parsed.statements, 1):
            meaningful = _significant(_flatten(statement.elements))
            if (meaningful and meaningful[0].span.start.line <= line
                    <= meaningful[-1].span.end.line):
                found.append((f"stmt-{i:06d}", statement))
        return tuple(found)

    def adjacent_edges(self, node_id: str) -> tuple[GraphEdge, ...]:
        """Return edges touching a known node; unknown IDs are errors, not empty results."""
        if not any(node.id == node_id for node in self.nodes):
            raise KeyError(node_id)
        return tuple(edge for edge in self.edges
                     if edge.source == node_id or edge.target == node_id)

    def grammar_inventory(self):
        return (standard_inventory(self.config.standard_profile)
                if self.config.standard_profile else grammar_register())

    def standard_details(self):
        """Produce partial standard artifacts and their diagnostics once per export."""
        if self.config.standard_profile == IEEE_716_1989:
            outer, diagnostics = inspect_outer_grammar(self.parsed)
            control, control_diagnostics = inspect_control_grammar(self.parsed, outer)
            symbols, symbol_diagnostics = inspect_declarations(self.parsed, outer, control)
            operations, operation_diagnostics = inspect_operations(self.parsed, control)
            transfers = inspect_transfers(self.parsed, control, symbols, (*self.parsed.diagnostics, *diagnostics, *control_diagnostics, *symbol_diagnostics, *operation_diagnostics))
            return {"standard_coverage_ledger": coverage_ledger(), "standard_transfer_evidence": transfers, "standard_boundary_observations": boundary_observations(
                        self.parsed, self.config.standard_profile),
                    "standard_outer_grammar": outer, "standard_control_grammar": control, "standard_symbol_evidence": symbols, "standard_operation_evidence": operations}, (*diagnostics, *control_diagnostics, *symbol_diagnostics, *operation_diagnostics)
        return {}, ()

    def standard_grammar(self):
        evidence, diagnostics = self.standard_details()
        return evidence.get("standard_outer_grammar"), diagnostics

    def standard_evidence(self):
        return self.standard_details()[0]

    def to_dict(self) -> dict[str, Any]:
        """Versioned, deterministic local artifact; may contain PRIVATE source text."""
        parsed = self.parsed
        extraction = self.indexed.extraction
        source = parsed.to_source()
        standard_evidence, standard_diagnostics = self.standard_details()
        hierarchy = self.hierarchy_for(standard_evidence)
        diagnostics = (*self.indexed.diagnostics, *hierarchy.diagnostics, *standard_diagnostics)
        kinds: dict[str, int] = {}
        for candidate in extraction.candidates:
            kinds[candidate.family] = kinds.get(candidate.family, 0) + 1
        return {
            "schema": ANALYSIS_SCHEMA,
            "source": {
                "name": parsed.source_name,
                "decoded_length": parsed.source_length,
                "decoded_text_sha256_utf8": sha256(source.encode("utf-8")).hexdigest(),
                "encoding_candidate": parsed.encoding_candidate,
                "source_roundtrip_complete": len(source) == parsed.source_length,
            },
            "source_policy": "local_only_contains_original_source_fragments",
            "interpretation": {
                "syntax": "structural_only",
                "operation_classification": "heuristic_candidates",
                "symbols": "lexical_candidates_with_structural_scope_evidence",
                "graph": "source_order_and_candidate_references_not_execution_or_causation",
                "grammar_validated": False,
                "hardware_semantics_verified": False,
            },
            "configuration": {
                **self.config.lexical_configuration(),
                "operation_heads": [
                    {"head": head, "family": family}
                    for head, family in extraction.configured_heads
                ],
                "symbols": self.config.symbols.to_dict(),
                "block_rules": [asdict(rule) for rule in self.config.block_rules],
                **({"control_flow": self.config.control_flow.to_dict()} if self.config.control_flow is not None else {}),
            },
            "coverage": structural_coverage(parsed, extraction.candidates),
            "grammar_register": self.grammar_inventory(),
            **standard_evidence,
            "statements": [
                {"id": f"stmt-{i:06d}", **statement.to_dict()}
                for i, statement in enumerate(parsed.statements, 1)
            ],
            "trailing_text": parsed.trailing_text,
            "structural_ast": hierarchy.to_dict(),
            "operations": [_json_safe(c.to_dict()) for c in extraction.candidates],
            "unclassified_statement_ids": list(extraction.unclassified_statement_ids),
            "scopes": list(self.indexed.scopes),
            "symbols": [_json_safe(s.to_dict()) for s in self.indexed.symbols],
            "references": [_json_safe(r.to_dict()) for r in self.indexed.references],
            "graph": {
                "nodes": [n.to_dict() for n in self.nodes],
                "edges": [e.to_dict() for e in self.edges],
            },
            "diagnostics": [d.to_dict() for d in diagnostics],
            "summary": {
                "statement_count": len(parsed.statements),
                "terminated_count": sum(s.terminator is not None for s in parsed.statements),
                "unclassified_count": len(extraction.unclassified_statement_ids),
                "operation_candidate_count": len(extraction.candidates),
                "operation_candidates_by_family": dict(sorted(kinds.items())),
                "candidate_scope_count": len(self.indexed.scopes),
                "symbol_candidate_count": len(self.indexed.symbols),
                "reference_candidate_count": len(self.indexed.references),
                "unique_name_match_count": sum(r.resolution == "unique_candidate"
                                               for r in self.indexed.references),
                "ambiguous_reference_count": sum(r.resolution == "ambiguous"
                                                 for r in self.indexed.references),
                "unresolved_reference_count": sum(r.resolution == "unresolved"
                                                  for r in self.indexed.references),
                "graph_node_count": len(self.nodes),
                "graph_edge_count": len(self.edges),
                "error_count": sum(d.severity == "error" for d in diagnostics),
                "warning_count": sum(d.severity == "warning" for d in diagnostics),
                "structural_ast_node_count": len(hierarchy.nodes),
                "grammar_validated_count": 0,
                "semantic_verified_count": 0,
            },
        }


def _json_safe(value: Any) -> Any:
    """Ensure the Python artifact uses JSON arrays rather than tuple internals."""
    if isinstance(value, tuple) or isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    return value


def _assemble(indexed: SymbolIndexResult, config: AnalysisConfig, hierarchy: SyntaxHierarchy) -> AnalysisResult:
    parsed = indexed.extraction.parsed
    extraction = indexed.extraction
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []

    def link(source: str, target: str, relationship: str, evidence: str) -> None:
        edges.append(GraphEdge(f"edge-{len(edges)+1:06d}", source, target,
                               relationship, evidence))

    for i, statement in enumerate(parsed.statements, 1):
        sid = f"stmt-{i:06d}"
        nodes.append(GraphNode(sid, "statement", sid, statement.head_candidate,
                               asdict(statement.span)))
    for operation in extraction.candidates:
        oid = f"op-{operation.statement_id.removeprefix('stmt-')}"
        nodes.append(GraphNode(oid, "operation_candidate", operation.statement_id,
                               operation.family, asdict(operation.span)))
        link(operation.statement_id, oid, "candidate_operation_annotation",
             "heuristic_exact_statement_head")
    for symbol in indexed.symbols:
        nodes.append(GraphNode(symbol.symbol_id, "symbol_candidate", symbol.statement_id,
                               symbol.name, asdict(symbol.span)))
        link(symbol.statement_id, symbol.symbol_id, "candidate_declaration",
             "opt_in_declaration_head")
    for reference in indexed.references:
        nodes.append(GraphNode(reference.reference_id, "reference_candidate",
                               reference.statement_id, reference.name, asdict(reference.span)))
        link(reference.statement_id, reference.reference_id, "candidate_reference_occurrence",
             reference.recognition)
        # Only lexical unique matches become links. Ambiguous alternatives
        # remain in references[].target_symbol_ids; don't choose an arbitrary one.
        if reference.resolution == "unique_candidate":
            link(reference.reference_id, reference.target_symbol_ids[0],
                 "candidate_unique_name_match", reference.recognition)
    for sid, tid in extraction.source_order_links:
        link(sid, tid, "adjacent_in_source", "source_statement_order_only")

    result = AnalysisResult(indexed, tuple(nodes), tuple(edges), config, hierarchy)
    if config.standard_profile == IEEE_716_1989:
        standard = result.standard_details()[0]
        source = parsed.to_source()
        for symbol in standard['standard_symbol_evidence']['symbols']:
            span = symbol['label_span']
            label = source[span['start']['offset']:span['end']['offset']]
            nodes.append(GraphNode(symbol['id'], 'symbol_candidate', symbol['statement_id'], label, span))
            link(symbol['statement_id'], symbol['id'], 'standard_declaration_candidate', symbol['status'])
        dependencies = standard['standard_transfer_evidence']['dependencies']
        edges.extend(GraphEdge(d['id'], d['source_statement_id'], d['target_statement_id'],
                               d['kind'], d['status']) for d in dependencies)
        result = replace(result, nodes=tuple(nodes), edges=tuple(edges))
    known = {node.id for node in nodes}
    if len(known) != len(nodes) or any(edge.source not in known or edge.target not in known
                                     for edge in edges):
        raise ValueError("analysis graph has duplicate IDs or dangling relationships")
    return result


def analyze_source(source: str, *, source_name: str = "<memory>",
                   config: AnalysisConfig | None = None) -> AnalysisResult:
    options = config or AnalysisConfig()
    extraction = extract_source(
        source, source_name=source_name, lexer_config=options.lexer,
        parse_config=options.parser, extraction_config=options.extraction,
    )
    hierarchy = build_hierarchy(extraction.parsed, options.block_rules)
    return _assemble(index_symbols(extraction, config=options.symbols, hierarchy=hierarchy), options, hierarchy)


def analyze_file(path: Path, *, config: AnalysisConfig | None = None,
                 max_bytes: int | None = DEFAULT_MAX_BYTES) -> AnalysisResult:
    options = config or AnalysisConfig()
    extraction = extract_file(
        path, lexer_config=options.lexer, parse_config=options.parser,
        extraction_config=options.extraction, max_bytes=max_bytes,
    )
    hierarchy = build_hierarchy(extraction.parsed, options.block_rules)
    return _assemble(index_symbols(extraction, config=options.symbols, hierarchy=hierarchy), options, hierarchy)
