"""Structural integrity checks for the partial IEEE 716-1995 typed AST.

These checks describe the tree contract. They do not validate grammar,
name binding, types or execution semantics.
"""
from collections import Counter

from ..python_syntax import SourcePositions

SCHEMA = 'code-analyzer.atlas.ieee716-1995.ast-verification@1'


def verify_typed_ast(ast, source):
    positions = SourcePositions(source)
    issues = []

    def issue(code, node_id=None, **details):
        issues.append({'code': code, 'node_id': node_id, **details})

    nodes = ast.get('nodes', [])
    by_id = {}
    spans = {}
    parents = {}
    for node in nodes:
        nid = node.get('id')
        if not isinstance(nid, str) or not nid:
            issue('invalid_id')
            continue
        if nid in by_id:
            issue('duplicate_id', nid)
            continue
        by_id[nid] = node
        parent = node.get('parent_id')
        if parent is not None and not isinstance(parent, str):
            issue('invalid_parent_id', nid)
        else:
            parents[nid] = parent
        for field in ('span', 'navigation_span'):
            span = node.get(field)
            if field == 'navigation_span' and span is None:
                continue
            try:
                start, end = span['start']['offset'], span['end']['offset']
                valid = (type(start) is int and type(end) is int and 0 <= start <= end <= len(source))
            except (TypeError, KeyError):
                valid = False
            if not valid:
                issue('invalid_span', nid, field=field)
                continue
            if span != positions.span(start, end):
                issue('position_mismatch', nid, field=field)
            if field == 'span':
                spans[nid] = (start, end)

    roots = [nid for nid in by_id if nid in parents and parents[nid] is None]
    declared = ast.get('root_ids', [])
    if (not isinstance(declared, list) or any(not isinstance(r, str) for r in declared)
            or len(declared) != len(set(declared)) or set(declared) != set(roots)):
        issue('root_ids_mismatch', declared=declared, actual=roots)
    if len(roots) != 1:
        issue('root_count', actual=len(roots))
    for nid, node in by_id.items():
        if nid not in parents:
            continue
        parent = parents[nid]
        if parent is None:
            if nid in spans and spans[nid] != (0, len(source)):
                issue('root_span_mismatch', nid)
        elif parent not in by_id:
            issue('missing_parent', nid, parent_id=parent)
        elif nid in spans and parent in spans:
            a, b = spans[nid]
            pa, pb = spans[parent]
            if not pa <= a <= b <= pb:
                issue('child_outside_parent', nid, parent_id=parent)

    # Follow parent links iteratively so deeply nested trees do not overflow.
    done = set()
    for nid in by_id:
        path = []
        seen = {}
        current = nid
        while current in by_id and current not in done:
            if current in seen:
                cycle = path[seen[current]:]
                issue('parent_cycle', current, cycle=cycle)
                break
            seen[current] = len(path)
            path.append(current)
            current = parents.get(current)
        done.update(path)

    count = Counter(i['code'] for i in issues)
    return {'schema': SCHEMA, 'status': 'structurally_consistent' if not issues else 'structural_issues',
            'node_count': len(nodes), 'root_count': len(roots), 'issues': issues,
            'issue_counts': dict(sorted(count.items())), 'grammar_conformance_verified': False,
            'semantics_verified': False}
