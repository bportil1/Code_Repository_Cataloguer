"""Partial declaration and scope evidence for IEEE 716-1989.

Sections 6.1–6.3, 6.7, 15.5 and 18.4.4.2. Not a type checker. Only
DECLARE envelopes and recognized procedure names are indexed; only direct
named-type positions are resolved. Other expressions, parameter declarations,
record members and cross-file/module linkage remain outside this pass.
"""
from dataclasses import asdict

from .ast import ParseDiagnostic
from .control_716_1989 import _items, _label, _punct, _recognize, _word


def _key(item):
    name = _label(item)
    if name is None or any(not 32 <= ord(c) <= 126 or c in "'$()" for c in name):
        return None
    return name.replace(' ', '')[:16] or None


def _span(item):
    return asdict(item.token.span)


def _split(items):
    # Groups are opaque: a record's internal semicolons do not split declarations.
    clauses = [[]]
    for item in items:
        if _punct(item, ';'):
            clauses.append([])
        else:
            clauses[-1].append(item)
    return clauses


def inspect_declarations(parsed, outer, control):
    """Build flat, source-linked records; do not silently use heuristic symbols."""
    scopes, symbols, references, declarations, diagnostics = [], [], [], [], []
    indexes = {}
    scope_meta = {}
    globals_by_key = {}
    externals = []
    body_started = set()
    statements = {r['statement_id']: r for r in control['statements']}
    blocks = {b['id']: b for b in control['blocks']}
    block_scope = {}

    def scope(scope_id, kind, parent, unit, opener=None):
        r = {'id': scope_id, 'kind': kind, 'parent_scope_id': parent,
             'unit_open_statement_id': unit, 'open_statement_id': opener}
        scopes.append(r)
        scope_meta[scope_id] = r
        indexes[scope_id] = {}
        return scope_id

    fragment = scope('scope-fragment', 'fragment', None, None)
    unit_scopes = {u['open_statement_id']: scope('scope-'+u['open_statement_id'], u['kind'], None,
                   u['open_statement_id'], u['open_statement_id']) for u in outer['units']}

    def issue(code, msg, span):
        diagnostics.append(ParseDiagnostic('IEEE1989_'+code, 'warning', msg, span, 'partial_symbols'))

    def add_symbol(item, sid, kind, attribute, scope_id, eligible):
        key = _key(item)
        r = {'id': 'symbol-'+sid+'-'+str(len(symbols)+1), 'statement_id': sid,
             'kind': kind, 'attribute': attribute, 'scope_id': scope_id,
             'label_span': _span(item), 'status': 'declaration_candidate'}
        symbols.append(r)
        if key is None:
            r['status'] = 'invalid_label'
            issue('DECLARATION_LABEL', 'Invalid declaration label shape (§15.5)', item.token.span)
            return r
        # Keep exact source identity through spans; avoid exporting raw labels in
        # the validation artifact. Keys are used only for in-memory resolution.
        if not eligible:
            r['status'] = 'invalid_placement_or_envelope'
            return r
        same = indexes[scope_id].setdefault(key, [])
        if same:
            r['status'] = 'duplicate_in_scope'
            issue('DUPLICATE_DECLARATION', 'Repeated declaration identity in a preamble (§6.3.4.1, §15.5)', item.token.span)
        same.append(r)
        if attribute == 'GLOBAL' and scope_meta[scope_id]['kind'] in ('program','module'):
            prior = globals_by_key.setdefault(key, [])
            if prior:
                issue('DUPLICATE_GLOBAL_DECLARATION', 'Repeated GLOBAL identity in this source (§6.3.4.1)', item.token.span)
            prior.append(r)
        elif attribute == 'EXTERNAL' and scope_meta[scope_id]['kind'] in ('program','module'):
            externals.append((key, r))
        return r

    def type_reference(item, sid, scope_id):
        key = _key(item)
        r = {'statement_id': sid, 'kind': 'direct_named_type', 'scope_id': scope_id,
             'span': _span(item), 'target_symbol_ids': [], 'status': 'unresolved_in_visible_prefix'}
        references.append(r)
        if key is None:
            r['status'] = 'invalid_label'
            issue('DECLARATION_LABEL', 'Invalid named-type label shape (§15.5)', item.token.span)
            return
        current = scope_id
        while current is not None:
            matches = indexes[current].get(key, [])
            if matches:
                r['target_symbol_ids'] = [s['id'] for s in matches]
                r['status'] = ('ambiguous' if len(matches)>1 else
                               'visible_type_candidate' if matches[0]['kind']=='type' else 'visible_non_type')
                return
            current = scope_meta[current]['parent_scope_id']
        # A partial source may depend on an unindexed declaration; do not
        # diagnose a complete-program semantic error from this evidence alone.

    for i, stmt in enumerate(parsed.statements, 1):
        sid = f'stmt-{i:06d}'
        context = statements.get(sid)
        if context is None:
            continue
        items = _items(stmt)
        if not items:
            continue
        unit = context['unit_open_statement_id']
        root = unit_scopes.get(unit, fragment)
        parent_block = context['parent_block_id']
        current = block_scope.get(parent_block, root)
        block = blocks.get(context.get('block_id'))
        if context.get('role') == 'open' and block is not None:
            if block['kind'] == 'procedure':
                current = root
                block_scope[block['id']] = scope('scope-'+block['id'], 'procedure', root, unit, sid)
                recognized = _recognize(items)
                if recognized is not None and len(items)>2:
                    attribute = 'EXTERNAL' if block['external'] else 'GLOBAL' if len(items)>4 and _word(items[4], 'GLOBAL') else 'LOCAL'
                    add_symbol(items[2], sid, 'procedure', attribute, root, True)
                continue
            block_scope[block['id']] = current
        if not _word(items[0], 'DECLARE'):
            if scope_meta[current]['kind'] == 'procedure':
                body_started.add(current)
            continue
        r = {'statement_id': sid, 'scope_id': current, 'span': asdict(stmt.span),
             'status': 'declaration_envelope_pending_payload', 'symbol_ids': []}
        declarations.append(r)
        idx, attribute = 2, 'LOCAL'
        valid = len(items)>2 and _punct(items[1]) and stmt.terminator is not None and stmt.terminator.lexeme=='$'
        if valid and (_word(items[idx], 'GLOBAL') or _word(items[idx], 'EXTERNAL')):
            attribute = items[idx].token.lexeme
            valid = idx+1<len(items) and _punct(items[idx+1])
            idx += 2
        kind = next((k.lower() for k in ('CONSTANT','TYPE','VARIABLE') if idx<len(items) and _word(items[idx],k)), None)
        if not valid or kind is None or idx+2>=len(items) or not _punct(items[idx+1]):
            r['status'] = 'invalid_declaration_envelope'
            issue('DECLARATION_SHAPE', 'Unrecognized DECLARE envelope (§6.3, §18.4.4.2)', stmt.span)
            continue
        r.update(kind=kind, attribute=attribute)
        eligible = True
        if parent_block is not None and blocks[parent_block]['kind'] != 'procedure':
            issue('DECLARATION_CONTROL_PLACEMENT', 'DECLARE belongs in a preamble, not a control segment (§6.1–6.2)', stmt.span)
            eligible = False
        if scope_meta[current]['kind']=='procedure':
            if attribute!='LOCAL':
                issue('DECLARATION_LOCAL_ATTRIBUTE', 'GLOBAL/EXTERNAL not allowed in a local preamble (§6.3.4.1)', stmt.span)
                eligible = False
            if current in body_started:
                issue('DECLARATION_LOCAL_ORDER', 'Local preamble precedes procedural body (§6.2, §6.7.3)', stmt.span)
                eligible = False
            if blocks.get(parent_block, {}).get('external'):
                eligible = False  # STD-04 already reports external body violation.
        if not eligible:
            r['status'] = 'invalid_declaration_placement'
        for clause in _split(items[idx+2:]):
            # Parse only label list and IS boundary; payload stays opaque.
            boundary = next((j for j,x in enumerate(clause) if _word(x,'IS')), None)
            lhs = clause[:boundary] if boundary is not None else []
            rhs = clause[boundary+1:] if boundary is not None else []
            names = lhs[::2]
            if (not rhs or not names or len(lhs)%2==0 or
                    any(_label(x) is None for x in names) or
                    any(not _punct(x) for x in lhs[1::2]) or (kind!='variable' and len(names)!=1)):
                r['status'] = 'invalid_declaration_envelope'
                issue('DECLARATION_CLAUSE', 'Invalid declaration label list or missing IS payload (§18.4.4.2)', stmt.span)
                continue
            clause_eligible = eligible
            if kind=='variable' and attribute=='EXTERNAL' and any(_word(x,'INITIAL') for x in rhs):
                issue('EXTERNAL_INITIAL', 'EXTERNAL variable cannot have INITIAL (§6.3.4.1)', stmt.span)
                clause_eligible = False
                r['status'] = 'invalid_declaration_envelope'
            if clause_eligible and kind in ('type','variable') and _label(rhs[0]) is not None:
                # Resolve before registering the new names, preserving source order.
                type_reference(rhs[0], sid, current)
            for item in names:
                sym = add_symbol(item, sid, kind, attribute, current, clause_eligible)
                r['symbol_ids'].append(sym['id'])
    links = []
    for key, external in externals:
        matches = [s for s in globals_by_key.get(key, []) if s['scope_id'] != external['scope_id']]
        links.append({'external_symbol_id': external['id'], 'global_candidate_ids': [s['id'] for s in matches],
                      'status': ('unresolved_in_source' if not matches else 'ambiguous' if len(matches)>1 else
                                 'kind_mismatch' if matches[0]['kind']!=external['kind'] else 'identity_candidate_type_check_pending')})
    return {'schema':'code-analyzer.atlas.ieee716-1989.symbol-evidence@1',
            'status':'partial_declarations_not_complete_symbol_or_type_validation',
            'scopes':scopes, 'declarations':declarations, 'symbols':symbols, 'references':references,
            'external_links':links}, tuple(diagnostics)
