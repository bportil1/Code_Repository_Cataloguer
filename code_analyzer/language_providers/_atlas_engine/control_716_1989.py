"""Partial structural grammar for C/ATLAS procedures and control constructs.

IEEE 716-1989 §§6.7, 10.1–10.3, 12.8, 18.3.3, 18.4.4.2, 18.4.4.5.
This pass recognizes envelopes, not expression/parameter productions or CFGs.
Flat records preserve source identity without recursively nesting blocks.
"""
from dataclasses import asdict

from .ast import GroupNode, ParseDiagnostic, TokenNode
from .standard_profiles import _TRIVIA
from .tokens import TokenKind


_CONTROL = {'IF': ('10.1', 'if'), 'WHILE': ('10.2', 'while'), 'FOR': ('10.3', 'for')}


def _word(item, value):
    return isinstance(item, TokenNode) and item.token.kind == TokenKind.IDENTIFIER and item.token.lexeme == value


def _punct(item, value=','):
    return isinstance(item, TokenNode) and item.token.kind == TokenKind.PUNCTUATION and item.token.lexeme == value


def _label(item):
    if isinstance(item, TokenNode) and item.token.kind == TokenKind.STRING:
        text = item.token.lexeme
        if len(text) > 2 and text.startswith("'") and text.endswith("'"):
            return text[1:-1]
    return None


def _group(item):
    return isinstance(item, GroupNode) and item.opener.lexeme == '(' and item.closer is not None and item.closer.lexeme == ')'


def _items(stmt):
    items = [x for x in stmt.elements if not isinstance(x, TokenNode) or x.token.kind not in _TRIVIA]
    if items and isinstance(items[0], TokenNode) and items[0].token.kind == TokenKind.NUMBER:
        items = items[1:]
    return items


def _recognize(items):
    """Return (role, kind, section, shape_ok, label, external, step_pending).

    Only top-level tokens are examined. Quoted text and nested punctuation
    cannot turn into control keywords. Expression contents are opaque.
    """
    if not items:
        return None
    first = items[0]
    if not isinstance(first, TokenNode) or first.token.kind != TokenKind.IDENTIFIER:
        return None
    head = first.token.lexeme
    if head in _CONTROL:
        section, kind = _CONTROL[head]
        valid = len(items) >= 5 and _punct(items[1]) and _punct(items[-2]) and _word(items[-1], 'THEN')
        if head == 'FOR' and valid:
            # Check only presence of a nonempty store and range; expression
            # parsing (including assignment validity) remains separate.
            body = items[2:-2]
            equals = [i for i, x in enumerate(body) if isinstance(x, TokenNode) and x.token.lexeme == '=']
            valid = bool(equals and 0 < equals[0] < len(body)-1)
        return 'open', kind, section+'.2', valid, None, False, False
    if head == 'DO':
        idx = 2 if len(items)>1 and _punct(items[1]) else 1
        if idx < len(items) and _word(items[idx], 'SIMULTANEOUS'):
            tail = items[idx+1:]
            return 'open', 'do_simultaneous', '12.8.2', idx == 2 and (not tail or (_punct(tail[0]) and len(tail)>1)), None, False, False
        if idx+1 < len(items) and _word(items[idx], 'TIMED') and _word(items[idx+1], 'DIGITAL'):
            tail = items[idx+2:]
            return 'open', 'do_timed_digital', '12.8.6', idx == 2 and len(tail)>1 and _punct(tail[0]), None, False, False
    if head == 'ELSE':
        return 'else', 'if', '10.1.5', len(items)==1, None, False, False
    if head == 'DEFINE':
        # A procedure's keyword follows its quoted label and optional scope.
        # Other DEFINE variants are not this pass's responsibility.
        if len(items) < 4 or not any(_word(x, 'PROCEDURE') for x in items[1:7]):
            return None
        name = _label(items[2])
        valid = _punct(items[1]) and name is not None and _punct(items[3])
        idx = 4
        external = False
        if idx < len(items) and (_word(items[idx], 'GLOBAL') or _word(items[idx], 'EXTERNAL')):
            external = _word(items[idx], 'EXTERNAL')
            valid = valid and idx+1 < len(items) and _punct(items[idx+1])
            idx += 2
        valid = valid and idx < len(items) and _word(items[idx], 'PROCEDURE')
        idx += 1
        if idx < len(items) and _group(items[idx]):
            idx += 1
        if idx < len(items) and _word(items[idx], 'RESULT'):
            valid = valid and idx+1 < len(items) and _group(items[idx+1])
            idx += 2
        return 'open', 'procedure', '6.7.2', valid and idx == len(items), name, external, False
    if head in ('END', 'LEAVE'):
        role = 'close' if head == 'END' else 'leave'
        # Recognize malformed separators for otherwise identifiable controls.
        idx = 2 if len(items)>1 and _punct(items[1]) else 1
        if idx >= len(items):
            return None
        obj = items[idx]
        tail = items[idx+1:]
        valid = idx == 2
        if role == 'close' and _word(obj, 'DO'):
            return role, 'do', '12.8.4', valid and not tail, None, False, False
        if isinstance(obj, TokenNode) and obj.token.kind == TokenKind.IDENTIFIER and obj.token.lexeme in _CONTROL:
            section, kind = _CONTROL[obj.token.lexeme]
            if role == 'close':
                valid = valid and (not tail or (len(tail)==2 and _punct(tail[0]) and _label(tail[1]) is not None))
                return role, kind, section+('.6' if kind=='if' else '.5'), valid, None, False, False
            step = len(tail)==2 and _word(tail[0], 'STEP') and isinstance(tail[1], TokenNode) and tail[1].token.kind == TokenKind.NUMBER
            return role, kind, section+'.4', valid and (not tail or step), None, False, step
        name = _label(obj)
        if name is not None:
            return role, 'procedure', '6.7.5' if role=='close' else '6.7.4', valid and not tail, name, False, False
    return None


def inspect_control_grammar(parsed, outer):
    records, blocks, diagnostics = [], [], []
    stack = []
    by_kind = {kind: [] for kind in ('procedure','if','while','for','do_simultaneous','do_timed_digital')}
    boundary_ids = {r['statement_id'] for r in outer['statements'] if r['status']=='boundary_shape_recognized'}
    unit_id = None
    body_units = {sid: u['open_statement_id'] for u in outer['units']
                  for sid in u['body_statement_ids']}

    def issue(code, message, stmt):
        diagnostics.append(ParseDiagnostic('IEEE1989_'+code, 'warning', message, stmt.span, 'partial_grammar'))

    def pop():
        frame = stack.pop()
        by_kind[frame['block']['kind']].pop()
        return frame

    def check_segment(frame, stmt):
        b = frame['block']
        if b['kind'] != 'procedure' and not frame['has_body']:
            issue('EMPTY_CONTROL_SEGMENT', 'Control segment has no recognized statement envelope (§18.3.3)', stmt)
            frame['invalid'] = True

    def flush():
        while stack:
            frame = pop()
            issue('UNCLOSED_CONTROL', 'No matching procedure/control terminator before source or unit boundary (§6.7, §10, §12.8)', frame['stmt'])

    for i, stmt in enumerate(parsed.statements, 1):
        sid = f'stmt-{i:06d}'
        if sid in boundary_ids:
            flush()
            unit_id = None
            continue
        member_unit = body_units.get(sid)
        if member_unit != unit_id:
            flush()
            unit_id = member_unit
        items = _items(stmt)
        if not items:
            continue
        frame = stack[-1] if stack else None
        r = {'statement_id': sid, 'unit_open_statement_id': unit_id,
             'parent_block_id': frame['block']['id'] if frame else None,
             'segment': frame['segment'] if frame else None,
             'span': asdict(stmt.span), 'status': 'body_production_pending'}
        records.append(r)
        if by_kind['procedure'] and any(isinstance(x, TokenNode) and x.token.kind == TokenKind.FLAG
                                        and x.token.lexeme == 'E' for x in stmt.elements):
            issue('PROCEDURE_ENTRY_FLAG', 'Entry flag inside procedure body (§6.7.3)', stmt)
            by_kind['procedure'][-1]['invalid'] = True
        recognized = _recognize(items)
        if not recognized:
            if frame:
                frame['has_body'] = True
                if frame['block']['external']:
                    issue('EXTERNAL_PROCEDURE_BODY', 'External procedure must have an empty body (§6.7.3)', stmt)
                    frame['invalid'] = True
            continue
        role, kind, section, valid, name, external, step = recognized
        r.update(role=role, kind=kind, section=section)
        if not valid or stmt.terminator is None or stmt.terminator.lexeme != '$':
            r['status'] = 'invalid_control_shape'
            issue('CONTROL_SHAPE', 'Invalid or incomplete procedure/control statement envelope (§'+section+')', stmt)
            if frame:
                frame['invalid'] = True
            continue
        r['status'] = 'control_envelope_recognized'
        if role == 'open':
            if kind == 'procedure' and frame:
                r['status'] = 'invalid_control_placement'
                issue('NESTED_PROCEDURE', 'Procedure definition cannot occur inside a procedure or control segment (§6.2, §6.7, §18.3.3)', stmt)
                frame['invalid'] = True
                continue
            if frame:
                frame['has_body'] = True
                if frame['block']['external']:
                    issue('EXTERNAL_PROCEDURE_BODY', 'External procedure must have an empty body (§6.7.3)', stmt)
                    frame['invalid'] = True
            b = {'id': 'block-'+sid, 'kind': kind, 'unit_open_statement_id': unit_id,
                 'parent_block_id': r['parent_block_id'], 'parent_segment': r['segment'],
                 'open_statement_id': sid, 'else_statement_id': None, 'close_statement_id': None,
                 'external': external, 'span': asdict(stmt.span), 'status': 'unclosed'}
            blocks.append(b)
            frame = {'block': b, 'stmt': stmt, 'name': name, 'segment': 'then' if kind=='if' else 'body',
                     'has_body': False, 'invalid': False}
            stack.append(frame)
            by_kind[kind].append(frame)
            r['block_id'] = b['id']
        elif role == 'else':
            if not frame or frame['block']['kind'] != 'if' or frame['block']['else_statement_id'] is not None:
                r['status'] = 'invalid_control_placement'
                issue('UNMATCHED_ELSE', 'ELSE requires the current IF and may occur only once (§10.1)', stmt)
                if frame:
                    frame['invalid'] = True
                continue
            check_segment(frame, stmt)
            frame['block']['else_statement_id'] = sid
            frame['segment'] = 'else'
            frame['has_body'] = False
            r['block_id'] = frame['block']['id']
        elif role == 'close':
            if not frame or (frame['block']['kind'] != kind and not (kind == 'do' and frame['block']['kind'] in ('do_simultaneous','do_timed_digital'))):
                r['status'] = 'invalid_control_placement'
                issue('UNMATCHED_CONTROL_END', 'Terminator does not match the innermost open procedure/control (§6.7, §10, §12.8)', stmt)
                if frame:
                    frame['invalid'] = True
                continue
            frame = pop()
            b = frame['block']
            check_segment(frame, stmt)
            mismatch = kind=='procedure' and name != frame['name']
            if mismatch:
                issue('PROCEDURE_NAME_MISMATCH', 'Procedure closing label differs from its definition (§6.7.5)', stmt)
            b['close_statement_id'] = sid
            b['span']['end'] = asdict(stmt.span.end)
            b['status'] = 'name_mismatch' if mismatch else ('paired_with_diagnostics' if frame['invalid'] else 'paired_envelopes_body_pending')
            r['block_id'] = b['id']
        else:
            if frame:
                frame['has_body'] = True
                if frame['block']['external']:
                    issue('EXTERNAL_PROCEDURE_BODY', 'External procedure must have an empty body (§6.7.3)', stmt)
                    frame['invalid'] = True
            candidate = by_kind[kind][-1] if by_kind[kind] else None
            if candidate is None or (kind=='procedure' and candidate['name'] != name):
                r['status'] = 'leave_target_not_found'
                issue('LEAVE_TARGET_NOT_FOUND', 'No matching enclosing structure in this source; target unresolved (§'+section+')', stmt)
            elif step:
                r['status'] = 'explicit_step_target_pending'
            else:
                r['enclosing_candidate_block_id'] = candidate['block']['id']
                r['status'] = 'enclosing_target_candidate'
    flush()
    return {'schema':'code-analyzer.atlas.ieee716-1989.control-grammar@1',
            'status':'partial_control_envelopes_not_conformance_or_cfg',
            'statements':records, 'blocks':blocks}, tuple(diagnostics)
