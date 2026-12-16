"""Partial grammar-informed syntax projection, not a complete C/ATLAS AST.

Consume the reviewed envelope evidence from STD-03–06 without inferring
new productions or execution semantics. Keep every existing statement and
lexical node, including malformed and unsupported payloads. Iterative forest
construction and span propagation support deeply nested control envelopes.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from .hierarchy import SyntaxHierarchy


@dataclass(frozen=True)
class StandardSyntaxHierarchy(SyntaxHierarchy):
    def summary(self):
        summary = super().summary()
        envelopes = [n for n in self.nodes if n['kind'] in ('standard_unit', 'standard_block')]
        summary.update(standard_envelope_count=len(envelopes),
                       standard_envelope_statuses=dict(sorted(Counter(n['status'] for n in envelopes).items())),
                       standard_statement_statuses=dict(sorted(Counter(n['status'] for n in self.nodes
                                                                     if n['kind'] == 'statement').items())))
        return summary

    def to_dict(self):
        return {**super().to_dict(), 'basis': 'ieee716_1989_partial_grammar_envelopes_and_lexical_payloads',
                'limitations': ['Only reviewed unit and control envelopes are represented as grammar structures.',
                                'Declaration and operation evidence classifies statement envelopes, not complete payload productions.',
                                'Unclosed envelopes use recovered member extents, not invented terminators.',
                                'Containment is not control flow, symbol binding or hardware semantics.']}


def project_standard_syntax(lexical, evidence):
    outer = evidence['standard_outer_grammar']
    control = evidence['standard_control_grammar']
    symbols = evidence['standard_symbol_evidence']
    operations = evidence['standard_operation_evidence']
    units = {u['open_statement_id']: u for u in outer['units']}
    blocks = {b['open_statement_id']: b for b in control['blocks']}
    unit_members = {sid: 'unit-'+opener for opener,u in units.items()
                    for sid in [opener, *u['body_statement_ids'], u['close_statement_id']] if sid is not None}
    contexts = {r['statement_id']: r for r in control['statements']}
    outer_records = {r['statement_id']: r for r in outer['statements']}
    declarations = {r['statement_id']: r for r in symbols['declarations']}
    ops = {r['statement_id']: r for r in operations['statements']}
    procedure_symbols = defaultdict(list)
    for s in symbols['symbols']:
        if s['kind'] == 'procedure':
            procedure_symbols[s['statement_id']].append(s['id'])
    nodes, children, roots = {}, defaultdict(list), []

    def append(n):
        ident, parent = n['id'], n['parent_id']
        if ident in nodes or (parent is not None and parent not in nodes):
            raise ValueError('Invalid standard syntax identity or parent')
        nodes[ident] = n
        (roots if parent is None else children[parent]).append(ident)

    def envelope(ident, kind, item, parent, section):
        sid = item['open_statement_id']
        append({'id': ident, 'kind': kind, 'name': item['kind'].replace('_',' ').upper(),
                'parent_id': parent, 'statement_id': sid, 'syntax_role': 'syntax',
                'span': {**item['span']}, 'status': item['status'], 'standard_section': section,
                'opener_statement_id': sid, 'closer_statement_id': item['close_statement_id'],
                'span_basis': 'paired_envelope' if item['close_statement_id'] else 'recovered_members'})

    for raw in lexical.nodes:
        n = dict(raw)
        if n['kind'] != 'statement':
            append(n)
            continue
        sid = n['id']
        o, c = outer_records[sid], contexts.get(sid, {})
        d, op = declarations.get(sid), ops.get(sid)
        unit = unit_members.get(sid)
        if sid in units:
            envelope(unit, 'standard_unit', units[sid], None, '3.1, 4.1, 18.3.3')
        if sid in blocks:
            b = blocks[sid]
            envelope(b['id'], 'standard_block', b, b['parent_block_id'] or unit,
                     c.get('section', '18.3.3'))
            nodes[b['id']]['else_statement_id'] = b['else_statement_id']
            nodes[b['id']]['parent_segment'] = b['parent_segment']
        n['parent_id'] = c.get('block_id') or c.get('parent_block_id') or unit
        n['status'] = 'payload_grammar_pending'
        classifications = {}
        if o.get('role') or o['status'] != 'body_production_pending':
            classifications['outer'] = {k:o[k] for k in ('role','section','status') if k in o}
        if c.get('role'):
            classifications['control'] = {k:c[k] for k in ('role','kind','section','status','segment') if k in c}
        if d is not None:
            classifications['declaration'] = {k:d[k] for k in ('kind','attribute','scope_id','status','symbol_ids') if k in d}
        if op is not None:
            classifications['operation'] = {k:op[k] for k in ('family','operation','section','status')}
        if sid in procedure_symbols:
            classifications['procedure_symbol_ids'] = procedure_symbols[sid]
        if classifications:
            n['standard_evidence'] = classifications
            primary = next((classifications[k] for k in ('outer','control','declaration','operation') if k in classifications), None)
            if primary:
                n['status'] = primary['status']
        if c.get('segment') is not None:
            n['control_segment'] = c['segment']
        append(n)

    # Grow recovered ancestors only from actual contained records. Keep the
    # original evidence artifacts intact (span dicts above are shallow copies).
    for n in reversed(list(nodes.values())):
        parent = n['parent_id']
        if parent is None:
            continue
        p = nodes[parent]
        if n['span']['end']['offset'] > p['span']['end']['offset']:
            if p.get('span_basis') != 'recovered_members':
                raise ValueError('Standard syntax child exceeds paired or lexical span')
            p['span']['end'] = n['span']['end']
        if n['span']['start']['offset'] < p['span']['start']['offset']:
            raise ValueError('Standard syntax child precedes parent')
    # Canonical preorder, even if a recovered trivia-only statement has no
    # control record and belongs directly to its unit.
    ordered, pending = [], list(reversed(roots))
    while pending:
        ident = pending.pop()
        ordered.append(nodes[ident])
        pending.extend(reversed(children[ident]))
    return StandardSyntaxHierarchy(tuple(ordered), lexical.diagnostics)
