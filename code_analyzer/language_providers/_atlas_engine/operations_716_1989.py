"""Source-linked procedural operation envelopes, IEEE 716-1989 §§11–13.

Reviewed formal productions in §§18.4.4.6–8 (printed pp. 18-31–18-38).
Only discriminants and selected outer field shapes are checked. No signal,
unit, expression, connection, timing or equipment semantics are inferred.
"""
from dataclasses import asdict

from .ast import GroupNode, ParseDiagnostic, TokenNode
from .control_716_1989 import _group, _items, _label, _punct, _word
from .tokens import TokenKind

# Each head is classified only in a standard-profile source statement.
_SIGNAL = {
    'SETUP': ('11.2.2', 'single_action'), 'CONNECT': ('11.2.3', 'single_action'),
    'DISCONNECT': ('11.2.4', 'single_action'), 'ARM': ('11.2.5', 'measured_group'),
    'FETCH': ('11.2.6', 'measured_group'), 'CHANGE': ('11.2.7', 'single_action'),
    'RESET': ('11.2.10', 'single_action'), 'APPLY': ('11.3.2', 'noun'),
    'REMOVE': ('11.3.3', 'opaque'), 'MEASURE': ('11.3.4', 'measured_group'),
    'MONITOR': ('11.3.5', 'measured_group'), 'VERIFY': ('11.3.6', 'measured_group'),
    'READ': ('11.3.7', 'measured_group'), 'INITIATE': ('11.3.8', 'measured_group'),
    'STIMULATE': ('11.4.2', 'opaque'), 'SENSE': ('11.4.3', 'opaque'),
    'PROVE': ('11.4.4', 'opaque'),
}


def _span(item):
    return item.token.span if isinstance(item, TokenNode) else item.span


def _fields(items):
    fields = [[]]
    for item in items:
        if _punct(item):
            fields.append([])
        else:
            fields[-1].append(item)
    return fields


def _field_starts(field, word):
    return bool(field and _word(field[0], word))


def _group_starts(item, word):
    return isinstance(item, GroupNode) and _field_starts(_items_group(item), word)


def _items_group(item):
    from .standard_profiles import _TRIVIA
    return [x for x in item.children if not isinstance(x, TokenNode) or x.token.kind not in _TRIVIA]


def _label_list(fields, allow_all):
    first = fields[0]
    labels = first[1:]
    if allow_all and len(fields) == 1 and len(labels) == 1 and _word(labels[0], 'ALL'):
        return True
    return (len(labels) == 1 and _label(labels[0]) is not None and
            all(len(f) == 1 and _label(f[0]) is not None for f in fields[1:]))


def _recognize(items):
    """Return family, operation, section, head size, partial shape validity."""
    if not items or not isinstance(items[0], TokenNode) or items[0].token.kind != TokenKind.IDENTIFIER:
        return None
    head = items[0].token.lexeme
    head_size = 2 if head == 'WAIT' and len(items)>1 and _word(items[1], 'FOR') else 1
    sep = len(items)>head_size and _punct(items[head_size])
    fields = _fields(items[head_size+1:] if sep else items[head_size:])
    valid = sep and all(fields)
    first = fields[0]
    second = fields[1] if len(fields)>1 else []
    if head == 'READ' and ((first and _group_starts(first[0], 'TIME')) or _field_starts(second, 'TIMER')):
        # TIME INTO store is distinguished from a signal READ. Store grammar is opaque.
        group = _items_group(first[0]) if first and isinstance(first[0], GroupNode) else []
        ok = (len(first)==1 and _group(first[0]) and len(group)>=3 and _word(group[0],'TIME')
              and _word(group[1],'INTO') and len(fields)==2 and len(second)==2
              and _word(second[0],'TIMER') and _label(second[1]) is not None)
        return 'timing', 'read_timer', '12.5', head_size, valid and ok
    if head == 'RESET' and _field_starts(first,'TIMER'):
        return 'timing','reset_timer','12.7',head_size,valid and _label_list(fields, True)
    if head_size==2:
        return 'timing','wait_for','12.6',head_size,valid
    if head in ('ENABLE','DISABLE') and _field_starts(first,'EVENT'):
        return 'signal',head.lower()+'_event',('11.2.8' if head=='ENABLE' else '11.2.9'),head_size,valid and _label_list(fields, head=='DISABLE')
    if head == 'DO' and _field_starts(first,'EXCHANGE'):
        # DO EXCHANGE is a standalone macro, not a timed block opener.
        mode = any(len(f)==1 and (_word(f[0],'PROCEED') or _word(f[0],'WAIT')) for f in fields[2:-1])
        return 'macro','do_exchange','13.3',head_size,valid and len(first)==1 and mode
    if head == 'UPDATE' and (len(fields)>1 and (_field_starts(second,'PROTOCOL') or _field_starts(second,'EXCHANGE'))):
        protocol = _field_starts(second,'PROTOCOL')
        return 'macro','update_protocol' if protocol else 'update_exchange','13.4',head_size,valid and len(first)==1 and _label(first[0]) is not None and len(second)==1 and (not protocol or len(fields)>2)
    if head not in _SIGNAL:
        return None
    section, shape = _SIGNAL[head]
    if shape == 'measured_group':
        valid = valid and len(first)==1 and _group(first[0]) and bool(_items_group(first[0])) and bool(second)
    elif shape == 'single_action' and first and isinstance(first[0], GroupNode):
        valid = valid and len(first)==1 and _group(first[0]) and bool(_items_group(first[0])) and bool(second)
    elif shape == 'noun':
        valid = valid and len(fields)>=2 and not isinstance(first[0], GroupNode)
    return 'signal', head.lower(), section, head_size, bool(valid)


def inspect_operations(parsed, control):
    """Export selected procedural envelopes and flat DO evidence, never execute."""
    records, diagnostics = [], []
    contexts = {r['statement_id']: r for r in control['statements']}
    for i, stmt in enumerate(parsed.statements, 1):
        sid = f'stmt-{i:06d}'
        items = _items(stmt)
        result = _recognize(items)
        if result is None:
            continue
        family, operation, section, head_size, valid = result
        valid = valid and stmt.terminator is not None and stmt.terminator.lexeme=='$'
        context = contexts.get(sid, {})
        fields = _fields(items[head_size+1:] if len(items)>head_size and _punct(items[head_size]) else items[head_size:])
        records.append({'statement_id': sid, 'family': family, 'operation': operation,
                        'section': section, 'span': asdict(stmt.span),
                        'head_span': {'start':asdict(_span(items[0]).start), 'end':asdict(_span(items[head_size-1]).end)},
                        'unit_open_statement_id': context.get('unit_open_statement_id'),
                        'parent_block_id': context.get('parent_block_id'), 'segment': context.get('segment'),
                        'fields': [({'start':asdict(_span(f[0]).start), 'end':asdict(_span(f[-1]).end)} if f else None) for f in fields],
                        'status': 'envelope_candidate_payload_pending' if valid else 'invalid_operation_envelope'})
        if not valid:
            diagnostics.append(ParseDiagnostic('IEEE1989_OPERATION_SHAPE','warning',
                'Incomplete or malformed selected operation envelope (§'+section+')',stmt.span,'partial_operations'))
    timing_blocks = [b for b in control['blocks'] if b['kind'] in ('do_simultaneous','do_timed_digital')]
    return {'schema':'code-analyzer.atlas.ieee716-1989.operation-evidence@1',
            'status':'partial_operation_envelopes_not_semantics_or_conformance',
            'statements':records,'timing_blocks':timing_blocks}, tuple(diagnostics)
