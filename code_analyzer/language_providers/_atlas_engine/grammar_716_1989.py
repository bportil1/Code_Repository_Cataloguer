"""Partial outer grammar: IEEE 716-1989 §§3.1, 4.1, 18.3.3, 18.4.4.1.

Independent implementation; only delimiter shape and outer pairing are checked.
Body productions and contextual name rules are deliberately not certified.
A file may be a standalone module or fragment, not necessarily a whole program.
"""
from dataclasses import asdict
from .ast import TokenNode, ParseDiagnostic
from .tokens import TokenKind
from .standard_profiles import _TRIVIA, _BOUNDARIES


def inspect_outer_grammar(parsed):
    records, units, diagnostics = [], [], []
    active = None
    names = set()
    program_seen = False
    module_seen = False

    def issue(code, message, stmt):
        diagnostics.append(ParseDiagnostic('IEEE1989_' + code, 'warning', message,
                                           stmt.span, 'partial_grammar'))

    def abandon():
        nonlocal active
        if active is not None:
            issue('UNCLOSED_UNIT', 'No matching unit terminator (§4.1)', active[1])
            units.append(active[0])
            active = None

    for i, stmt in enumerate(parsed.statements, 1):
        sid = f'stmt-{i:06d}'
        items = [x for x in stmt.elements if not isinstance(x, TokenNode) or x.token.kind not in _TRIVIA]
        if items and isinstance(items[0], TokenNode) and items[0].token.kind == TokenKind.NUMBER:
            items = items[1:]
        head = tuple(x.token.lexeme for x in items[:4] if isinstance(x, TokenNode))
        kinds = (TokenKind.IDENTIFIER, TokenKind.PUNCTUATION, TokenKind.IDENTIFIER, TokenKind.IDENTIFIER)
        role = (_BOUNDARIES.get(head) if len(head) == 4 and
                all(x.token.kind == k for x, k in zip(items[:4], kinds)) else None)
        record = {'statement_id': sid, 'status': 'body_production_pending', 'span': asdict(stmt.span)}
        records.append(record)
        if not role:
            if items and isinstance(items[0], TokenNode) and items[0].token.lexeme.upper() in ('BEGIN','TERMINATE'):
                record['status'] = 'invalid_boundary_shape'
                issue('BOUNDARY_SHAPE', 'Unrecognized program/module delimiter (§4.1); retained for recovery', stmt)
            if active is not None:
                active[0]['body_statement_ids'].append(sid)
            continue
        kind, section = role
        unit_type, action = kind.split('_')
        record.update(role=kind, section=section)
        tail = items[4:]
        name = None
        valid = not tail and unit_type == 'program'
        if len(tail) == 1 and isinstance(tail[0], TokenNode):
            t = tail[0].token
            if t.kind == TokenKind.STRING and len(t.lexeme) > 2 and t.lexeme.startswith("'") and t.lexeme.endswith("'"):
                name = t.lexeme[1:-1]
                valid = True
        if not valid or stmt.terminator is None or stmt.terminator.lexeme != '$':
            record['status'] = 'invalid_boundary_shape'
            issue('BOUNDARY_SHAPE', 'Delimiter requires its specified name field and dollar terminator (§18.4.4.1)', stmt)
            if active is not None:
                active[0]['body_statement_ids'].append(sid)
            continue
        record['status'] = 'boundary_shape_recognized'
        # Names are used internally for comparisons, never exported by validation.
        if action == 'open':
            if active is not None:
                issue('NESTED_UNIT', 'Program/module units cannot nest (§18.3.3)', stmt)
                abandon()
            if unit_type == 'program':
                if program_seen or module_seen:
                    issue('PROGRAM_ORDER', 'Program must precede modules and occur once in a complete program (§18.3.3)', stmt)
                program_seen = True
            else:
                module_seen = True
                if name in names:
                    issue('DUPLICATE_MODULE', 'Repeated module name within source (§4.1.3)', stmt)
                names.add(name)
            active = ({'kind': unit_type, 'open_statement_id': sid, 'close_statement_id': None,
                       'body_statement_ids': [], 'status': 'unclosed', 'span': asdict(stmt.span)}, stmt, name)
        elif active is None:
            issue('ORPHAN_TERMINATOR', 'Unit terminator has no corresponding opener in this source (§4.1)', stmt)
        elif active[0]['kind'] != unit_type:
            issue('UNIT_KIND_MISMATCH', 'Unit terminator does not match opener kind (§4.1)', stmt)
        else:
            unit, opener, opening_name = active
            unit['close_statement_id'] = sid
            unit['span']['end'] = asdict(stmt.span.end)
            # An omitted program closing name is allowed. A supplied closing
            # name must agree with the opener; module names are mandatory.
            mismatch = name is not None and name != opening_name
            unit['status'] = 'name_mismatch' if mismatch else 'paired_boundaries_body_pending'
            if mismatch:
                issue('UNIT_NAME_MISMATCH', 'Closing name differs from opening name (§4.1)', stmt)
            if unit_type == 'program' and not unit['body_statement_ids']:
                issue('EMPTY_PROGRAM_BODY', 'Program lacks a main procedural structure (§18.3.3)', stmt)
            units.append(unit)
            active = None
    abandon()
    return {'schema': 'code-analyzer.atlas.ieee716-1989.outer-grammar@1',
            'status': 'partial_outer_grammar_not_conformance',
            'statements': records, 'units': units}, tuple(diagnostics)
