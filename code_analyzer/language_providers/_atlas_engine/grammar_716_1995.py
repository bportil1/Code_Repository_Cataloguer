"""Edition-isolated, source-anchored formal-production matching for IEEE 716-1995.

ATLAS95-06 supplies a deterministic grammar *framework*, not a complete grammar.
The four unit boundary shapes of §18.6.2 and a separate DECLARE subset
of §18.6.3 are recognized. Other families remain unimplemented. Matching
is exact against significant lexemes; no generic/1989 grammar fallback occurs.
Only structurally matched and fully consumed productions produce evidence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .ast import GroupNode, TokenNode
from .tokens import Token, TokenKind


@dataclass(frozen=True)
class Terminal:
    lexeme: str | None = None
    kind: TokenKind | None = None
    capture: str | None = None

    def matches(self, token: Token) -> bool:
        return (self.lexeme is None or token.lexeme == self.lexeme) and (
            self.kind is None or token.kind == self.kind)


@dataclass(frozen=True)
class OptionalPart:
    part: object


@dataclass(frozen=True)
class Sequence:
    parts: tuple[object, ...]


@dataclass(frozen=True)
class Alternatives:
    parts: tuple[object, ...]


@dataclass(frozen=True)
class Production:
    name: str
    reference: str
    formal_lines: str
    expression: object


@dataclass(frozen=True)
class Match:
    end: int
    captures: tuple[tuple[str, Token], ...]


def _match(part: object, tokens: tuple[Token, ...], at: int) -> Match | None:
    """Left-to-right matching, no implicit recoveries or epsilon alternatives."""
    if isinstance(part, Terminal):
        if at >= len(tokens) or not part.matches(tokens[at]):
            return None
        return Match(at + 1, ((part.capture, tokens[at]),) if part.capture else ())
    if isinstance(part, Sequence):
        cursor, captured = at, ()
        for item in part.parts:
            result = _match(item, tokens, cursor)
            if result is None:
                return None
            cursor, captured = result.end, captured + result.captures
        return Match(cursor, captured)
    if isinstance(part, Alternatives):
        # Grammar authors must order overlapping alternatives explicitly.
        for option in part.parts:
            result = _match(option, tokens, at)
            if result is not None:
                return result
        return None
    if isinstance(part, OptionalPart):
        return _match(part.part, tokens, at) or Match(at, ())
    raise TypeError(f"Unknown grammar expression: {type(part).__name__}")


def _boundary(action: str, noun: str, section: str, lines: str) -> Production:
    # §18.6.2: fstatno is inspected separately by statement_716_1995.
    # The syntax body is matched here against tokenized significant lexemes.
    return Production(
        f"{action.lower()}-atlas-{noun.lower()}-statement", section, lines,
        Sequence((Terminal(action, TokenKind.IDENTIFIER),
                  Terminal(",", TokenKind.PUNCTUATION),
                  Terminal("ATLAS", TokenKind.IDENTIFIER),
                  Terminal(noun, TokenKind.IDENTIFIER),
                  (OptionalPart(Terminal(kind=TokenKind.STRING, capture="name"))
                   if noun == "PROGRAM" else Terminal(kind=TokenKind.STRING, capture="name")),
                  Terminal("$", TokenKind.PUNCTUATION))))


BOUNDARY_PRODUCTIONS = (
    _boundary("BEGIN", "PROGRAM", "4.1.1", "34–37"),
    _boundary("TERMINATE", "PROGRAM", "4.1.2", "39–42"),
    _boundary("BEGIN", "MODULE", "4.1.3", "44–47"),
    _boundary("TERMINATE", "MODULE", "4.1.4", "49–52"),
)


def _flatten(elements):
    for element in elements:
        if isinstance(element, TokenNode):
            yield element.token
        elif isinstance(element, GroupNode):
            yield element.opener
            yield from _flatten(element.children)
            if element.closer is not None:
                yield element.closer


def inspect_grammar(parsed):
    """Produce JSON-safe 1995 production evidence, never a conformance claim.

    Consumes the already parsed lossless source records; statement fields are
    observed independently. Unsupported statements remain explicitly pending.
    """
    records = []
    for index, stmt in enumerate(parsed.statements, 1):
        # Do not make commentary into executable productions.
        tokens = tuple(t for t in _flatten(stmt.elements) if t.kind not in (
            TokenKind.WHITESPACE, TokenKind.NEWLINE, TokenKind.COMMENT, TokenKind.FLAG))
        if stmt.terminator is not None:
            tokens += (stmt.terminator,)
        if not tokens:
            continue
        # A source statement starts with the one-column flag and a six-column
        # number. Do not infer field positions from the token list.
        first = tokens[0].span.start.offset
        # Locate the fixed fields on the physical line, independently of
        # leading blank lines and commentary envelopes.
        prefix = stmt.text[:max(0, first - stmt.span.start.offset)]
        line_start = stmt.span.start.offset + max(prefix.rfind("\n"), prefix.rfind("\r")) + 1 if ("\n" in prefix or "\r" in prefix) else stmt.span.start.offset
        field_end = line_start + 7
        body = tuple(t for t in tokens if t.span.start.offset >= field_end)
        if not body:
            continue
        record = {"statement_id": f"stmt-{index:06d}",
                  "status": "production_pending", "span": asdict(stmt.span)}
        for production in BOUNDARY_PRODUCTIONS:
            matched = _match(production.expression, body, 0)
            if matched is not None and matched.end == len(body):
                record.update({"status": "boundary_shape_recognized_not_conformance",
                              "production": production.name,
                              "reference": production.reference,
                              "formal_lines": production.formal_lines,
                              "captures": {name: {"lexeme": token.lexeme,
                                                  "span": asdict(token.span)}
                                           for name, token in matched.captures}})
                break
        else:
            # A boundary-looking source must not be silently considered valid.
            if body[0].lexeme in ("BEGIN", "TERMINATE"):
                record["status"] = "unrecognized_boundary_shape"
        if body[0].lexeme == "DECLARE" and stmt.terminator is not None:
            import re
            relative = line_start - stmt.span.start.offset
            header = stmt.text[relative:relative + 7]
            if re.fullmatch(r"[ E](?:[0-9]{6}| {4}[0-9]{2}| {6})", header):
                from .declarations_716_1995 import parse_declaration
                tree, reason = parse_declaration(body)
                if tree is not None:
                    record.update(status="declaration_subset_recognized_not_conformance",
                                  production="declare-statement", reference="6.3",
                                  formal_lines="78–146", declaration_tree=tree)
                else:
                    record.update(status="declaration_subset_unrecognized", declaration_reason=reason)
        if body[0].lexeme in ("DEFINE", "END", "LEAVE") and stmt.terminator is not None:
            import re
            relative = line_start - stmt.span.start.offset
            header = stmt.text[relative:relative + 7]
            if re.fullmatch(r"[ E](?:[0-9]{6}| {4}[0-9]{2}| {6})", header):
                from .procedures_716_1995 import parse_procedure
                tree, _ = parse_procedure(body)
                if tree is not None:
                    record.update(status="procedure_shape_candidate_not_conformance",
                                  production=tree["kind"].replace("_", "-"),
                                  reference={"define": "6.6.2", "end": "6.6.5", "leave": "6.6.4"}[tree["fields"]["action"]],
                                  formal_lines={"define": "177–183", "end": "193–195", "leave": "189–191"}[tree["fields"]["action"]],
                                  procedure_tree=tree)
        if body[0].lexeme in ("INCLUDE", "REQUIRE") and stmt.terminator is not None:
            import re
            relative = line_start - stmt.span.start.offset
            if re.fullmatch(r"[ E](?:[0-9]{6}| {4}[0-9]{2}| {6})", stmt.text[relative:relative+7]):
                from .requirements_716_1995 import parse_requirement
                tree = parse_requirement(body)
                if tree:
                    record.update(status="requirement_subset_recognized_not_conformance",
                                  production=tree["kind"].replace("_", "-"),
                                  reference="6.8" if body[0].lexeme == "INCLUDE" else "6.7",
                                  requirement_tree=tree)
        if body[0].lexeme == "DEFINE" and stmt.terminator is not None and not record.get("procedure_tree"):
            from .signals_716_1995 import parse_signal
            tree = parse_signal(body)
            if tree:
                record.update(status="signal_fields_candidate_not_conformance",
                              production="define-signal-statement", reference="6.5",
                              formal_lines="157–170", signal_tree=tree)
        if body[0].lexeme == "IDENTIFY" and stmt.terminator is not None:
            from .events_716_1995 import parse_event
            tree = parse_event(body)
            if tree:
                record.update(status="event_subset_candidate_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="6.10–6.15", event_tree=tree)
        if body[0].lexeme in ("DEFINE", "END") and stmt.terminator is not None:
            from .digital_config_716_1995 import parse_digital
            tree = parse_digital(body)
            if tree:
                record.update(status="digital_shape_candidate_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="6.16", digital_tree=tree)
        if body[0].lexeme in ("EXTEND", "ESTABLISH") and stmt.terminator is not None:
            from .extensions_716_1995 import parse_extension
            tree = parse_extension(body)
            if tree:
                record.update(status="extension_envelope_candidate_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="6.17" if body[0].lexeme == "EXTEND" else "6.18",
                              extension_tree=tree)
        if body[0].lexeme in ("DEFINE", "SPECIFY") and stmt.terminator is not None:
            from .complex_signals_716_1995 import parse_complex
            tree = parse_complex(body)
            if tree:
                record.update(status="complex_signal_envelope_candidate_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="6.21", complex_tree=tree)
        if body[0].lexeme == "CALCULATE" and stmt.terminator is not None:
            from .expressions_716_1995 import parse_calculation
            tree = parse_calculation(body)
            if tree:
                record.update(status="calculate_subset_not_conformance", production="calculate-statement",
                              reference="8.1", formal_lines="719–735", calculation_tree=tree)
        if body[0].lexeme in ("INPUT", "OUTPUT") and stmt.terminator is not None:
            from .io_716_1995 import parse_io
            tree = parse_io(body)
            if tree:
                record.update(status="io_subset_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="9.1" if body[0].lexeme == "INPUT" else "9.2",
                              io_tree=tree)
        if body[0].lexeme in ("ENABLE", "DISABLE") and stmt.terminator is not None:
            from .io_716_1995 import parse_file_access
            tree = parse_file_access(body)
            if tree:
                record.update(status="file_access_subset_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="9.3" if body[0].lexeme == "ENABLE" else "9.4",
                              io_tree=tree)
        if body[0].lexeme in ("IF", "ELSE", "END", "LEAVE") and stmt.terminator is not None:
            from .conditionals_716_1995 import parse_conditional
            tree = parse_conditional(body)
            if tree:
                record.update(status="conditional_subset_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="10.1", conditional_tree=tree)
        if body[0].lexeme in ("WHILE", "FOR", "END", "LEAVE") and stmt.terminator is not None:
            from .iterations_716_1995 import parse_iteration
            tree = parse_iteration(body)
            if tree:
                record.update(status="iteration_subset_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="10.2" if "while" in tree["kind"] else "10.3",
                              iteration_tree=tree)
        if body[0].lexeme in ("GO", "PERFORM", "FINISH") and stmt.terminator is not None:
            from .transfers_716_1995 import parse_transfer
            tree = parse_transfer(body)
            if tree:
                reference = {"GO": "10.4", "PERFORM": "10.5", "FINISH": "10.6"}[body[0].lexeme]
                record.update(status="transfer_subset_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference=reference, transfer_tree=tree)
        if body[0].lexeme in ("SETUP", "CONNECT", "DISCONNECT", "ARM", "FETCH", "CHANGE",
                              "RESET", "ENABLE", "DISABLE") and stmt.terminator is not None:
            from .single_actions_716_1995 import parse_single_action
            tree = parse_single_action(body)
            if tree:
                record.update(status="single_action_partial_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="11.2", single_action_tree=tree)
        if body[0].lexeme in ("APPLY", "REMOVE", "MEASURE", "MONITOR", "VERIFY", "READ", "INITIATE") and stmt.terminator is not None:
            from .multiple_actions_716_1995 import parse_multiple_action
            tree = parse_multiple_action(body)
            if tree:
                record.update(status="multiple_action_envelope_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="11.3", multiple_action_tree=tree)
        if body[0].lexeme in ("STIMULATE", "SENSE", "PROVE") and stmt.terminator is not None:
            from .digital_statements_716_1995 import parse_digital_statement
            tree = parse_digital_statement(body)
            if tree:
                record.update(status="digital_envelope_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="11.4", digital_statement_tree=tree)
        if body[0].lexeme in ("READ", "RESET", "WAIT", "DO", "END") and stmt.terminator is not None:
            from .timing_716_1995 import parse_timing
            tree = parse_timing(body)
            if tree:
                record.update(status="timing_partial_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="12.0", timing_tree=tree)
        if body[0].lexeme in ("DO", "UPDATE", "FETCH", "ENABLE", "CONNECT", "DISCONNECT", "DISABLE") and stmt.terminator is not None:
            from .databus_716_1995 import parse_databus
            tree = parse_databus(body)
            if tree:
                record.update(status="databus_envelope_not_conformance",
                              production=tree["kind"].replace("_", "-"),
                              reference="13", databus_tree=tree)
        records.append(record)
    return {"schema": "code-analyzer.atlas.ieee716-1995.formal-grammar@1",
            "status": "partial_productions_not_conformance",
            "edition": "ieee-716-1995",
            "registered_productions": [{"name": p.name, "reference": p.reference,
                                         "formal_lines": p.formal_lines} for p in BOUNDARY_PRODUCTIONS],
            "partial_families": [
                {"name": "databus-statements", "reference": "13.2–13.8", "formal_lines": "1311–1409"},
                {"name": "timing-statements", "reference": "12.2–12.5", "formal_lines": "1200–1267"},
                {"name": "digital-statements", "reference": "11.4", "formal_lines": "1143–1187"},
                {"name": "multiple-action-statements", "reference": "11.3", "formal_lines": "1074–1141"},
                {"name": "single-action-statements", "reference": "11.2", "formal_lines": "976–1072"},
                {"name": "go-to-statement", "reference": "10.4", "formal_lines": "925–928"},
                {"name": "perform-statement", "reference": "10.5", "formal_lines": "930–935"},
                {"name": "finish-statement", "reference": "10.6", "formal_lines": "937–939"},
                {"name": "while-then", "reference": "10.2", "formal_lines": "874–895"},
                {"name": "for-then", "reference": "10.3", "formal_lines": "897–923"},
                {"name": "if-then-else", "reference": "10.1", "formal_lines": "846–872"},
                {"name": "input-output", "reference": "9.1–9.2", "formal_lines": "773–810"},
                {"name": "calculate-statement", "reference": "8.1", "formal_lines": "719–735"},
                {"name": "complex-signal-structure", "reference": "6.21", "formal_lines": "614–689"},
                {"name": "extend-statement", "reference": "6.17", "formal_lines": "407–508"},
                {"name": "establish-protocol-statement", "reference": "6.18", "formal_lines": "510–521"},
                {"name": "digital-configuration", "reference": "6.16", "formal_lines": "303–405"},
                {"name": "identify-statements", "reference": "6.9–6.15", "formal_lines": "228–301"},
                {"name": "define-signal-statement", "reference": "6.5", "formal_lines": "157–170"},
                {"name": "include-statement", "reference": "6.8", "formal_lines": "222–226"},
                {"name": "require-statement", "reference": "6.7", "formal_lines": "197–220"},
                {"name": "declare-statement", "reference": "6.3", "formal_lines": "78–146"},
                {"name": "define-procedure-statement", "reference": "6.6.2", "formal_lines": "177–183"},
                {"name": "leave-procedure-statement", "reference": "6.6.4", "formal_lines": "189–191"},
                {"name": "end-procedure-statement", "reference": "6.6.5", "formal_lines": "193–195"}],
            "statements": records}
