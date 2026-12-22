"""Audit links between partial 1995 semantic evidence and the typed AST.

A consistent report establishes evidence integrity only. It cannot establish
visibility, type compatibility, runtime binding or IEEE conformance.
"""
from collections import Counter

SCHEMA = 'code-analyzer.atlas.ieee716-1995.semantic-verification@1'


def verify_semantic_evidence(ast, symbols, scopes, types, expressions, structure=None):
    issues = []

    def issue(code, **details):
        issues.append({'code': code, **details})

    nodes = {n['id']: n for n in ast['nodes']}
    scope_map = {s['id']: s for s in symbols['scopes']}
    symbol_map = {s['id']: s for s in symbols['symbols']}
    if len(nodes) != len(ast['nodes']):
        issue('duplicate_ast_id')
    if len(scope_map) != len(symbols['scopes']):
        issue('duplicate_scope_id')
    if len(symbol_map) != len(symbols['symbols']):
        issue('duplicate_symbol_id')
    if structure and structure['status'] != 'structurally_consistent':
        issue('ast_structure_inconsistent')

    for scope in symbols['scopes']:
        sid = scope['id']
        if sid not in nodes:
            issue('scope_node_missing', scope_id=sid)
        parent = scope.get('parent_scope')
        if parent is not None and parent not in scope_map:
            issue('scope_parent_missing', scope_id=sid, parent_scope=parent)

    done = set()
    for sid in scope_map:
        path = []
        seen = {}
        current = sid
        while current in scope_map and current not in done:
            if current in seen:
                issue('scope_cycle', scope_ids=path[seen[current]:])
                break
            seen[current] = len(path)
            path.append(current)
            current = scope_map[current].get('parent_scope')
        done.update(path)

    for symbol in symbols['symbols']:
        sid, nid = symbol['id'], symbol['node_id']
        node = nodes.get(nid)
        if node is None:
            issue('symbol_node_missing', symbol_id=sid, node_id=nid)
        elif symbol.get('name') != node.get('name') or symbol.get('span') != node.get('span'):
            issue('symbol_source_mismatch', symbol_id=sid, node_id=nid)
        if symbol['scope_id'] not in scope_map:
            issue('symbol_scope_missing', symbol_id=sid)

    reference_counts = Counter()
    for ref in scopes['references']:
        nid = ref['node_id']
        reference_counts[ref['status']] += 1
        node = nodes.get(nid)
        if node is None:
            issue('reference_node_missing', node_id=nid)
        elif ref.get('name') != node.get('name') or ref.get('span') != node.get('span'):
            issue('reference_source_mismatch', node_id=nid)
        count = len(ref['candidate_symbol_ids'])
        expected = 'ambiguous_candidate' if count > 1 else 'lexical_candidate' if count else 'unresolved'
        if ref['status'] != expected:
            issue('reference_status_mismatch', node_id=nid)
        chain = ref['scope_chain']
        for inner, outer in zip(chain, chain[1:]):
            if inner in scope_map and scope_map[inner].get('parent_scope') != outer:
                issue('scope_chain_mismatch', node_id=nid, scope_id=inner)
        for scope_id in chain:
            if scope_id not in scope_map:
                issue('reference_scope_missing', node_id=nid, scope_id=scope_id)
        for sid in ref['candidate_symbol_ids']:
            symbol = symbol_map.get(sid)
            if symbol is None:
                issue('reference_symbol_missing', node_id=nid, symbol_id=sid)
            elif symbol['name'] != ref['name'] or symbol['scope_id'] not in ref['scope_chain']:
                issue('reference_candidate_mismatch', node_id=nid, symbol_id=sid)

    for declaration in types['declarations']:
        sid = declaration['symbol_id']
        if sid not in symbol_map:
            issue('type_symbol_missing', symbol_id=sid)
        pending = [declaration['type']]
        while pending:
            part = pending.pop()
            if part['node_id'] not in nodes:
                issue('type_node_missing', node_id=part['node_id'], symbol_id=sid)
            pending.extend(part.get('parts', ()))

    families = Counter()
    seen = set()
    for expression in expressions['expressions']:
        nid, family = expression['node_id'], expression['family']
        if nid in seen:
            issue('duplicate_expression', node_id=nid)
        seen.add(nid)
        if nid not in nodes:
            issue('expression_node_missing', node_id=nid)
        if family not in ('numeric', 'digital', 'character', 'boolean', 'unknown'):
            issue('unknown_expression_family', node_id=nid, family=family)
        families[family] += 1

    observations = {
        'symbols': len(symbol_map), 'scopes': len(scope_map),
        'reference_statuses': dict(sorted(reference_counts.items())),
        'typed_declarations': len(types['declarations']),
        'expression_families': dict(sorted(families.items())),
        'semantic_diagnostics': {
            'symbols': len(symbols.get('diagnostics', [])),
            'types': len(types.get('diagnostics', [])),
            'expressions': len(expressions.get('diagnostics', []))}}
    return {'schema': SCHEMA, 'status': 'evidence_consistent' if not issues else 'evidence_inconsistent',
            'issues': issues, 'issue_counts': dict(sorted(Counter(i['code'] for i in issues).items())),
            'observations': observations, 'semantic_validation_verified': False,
            'limitations': ['Candidate resolution and expression families remain partial.',
                            'Visibility, type compatibility and runtime behavior are unverified.']}
