"""Integrity audit of partial 1995 graph projections and their AST anchors."""
from collections import Counter

SCHEMA = 'code-analyzer.atlas.ieee716-1995.graph-verification@1'


def verify_graphs(ast, control, data, signals, timing, calls, resources, databus):
    ast_ids = {n['id'] for n in ast['nodes']}
    issues, metrics = [], {}

    def issue(graph, code, **details):
        issues.append({'graph': graph, 'code': code, **details})

    def index(name, rows, *, anchored=True):
        result = {}
        for row in rows:
            nid = row['id']
            if nid in result:
                issue(name, 'duplicate_node', node_id=nid)
            result[nid] = row
            if anchored and nid not in ast_ids:
                issue(name, 'missing_ast_anchor', node_id=nid)
        return result

    def edges(name, rows, sources, targets):
        for edge in rows:
            for field, allowed in (('source', sources), ('target', targets)):
                if edge.get(field) not in allowed:
                    issue(name, 'missing_edge_endpoint', endpoint=field, node_id=edge.get(field))
            for field in ('reference_node_id', 'call_node_id'):
                if field in edge and edge[field] not in ast_ids:
                    issue(name, 'missing_evidence_anchor', field=field, node_id=edge[field])

    controls = {}
    for graph in control['graphs']:
        scope = graph['scope_id']
        if scope in controls:
            issue('control', 'duplicate_scope', scope_id=scope)
        if scope not in ast_ids:
            issue('control', 'missing_scope_anchor', scope_id=scope)
        vertices = index('control', graph['nodes'], anchored=False)
        controls[scope] = vertices
        entry, exit_id = graph['entry'], graph['exit']
        for nid, kind in ((entry, 'entry'), (exit_id, 'exit')):
            if nid not in vertices:
                issue('control', 'missing_boundary', node_id=nid)
            elif vertices[nid]['kind'] != kind:
                issue('control', 'boundary_kind_mismatch', node_id=nid)
        for nid in vertices:
            if nid not in (entry, exit_id) and nid not in ast_ids:
                issue('control', 'missing_ast_anchor', node_id=nid)
        edges('control', graph['edges'], vertices, vertices)
        for row in graph['unresolved']:
            if row['node_id'] not in vertices:
                issue('control', 'missing_unresolved_node', node_id=row['node_id'])
    metrics['control'] = {'graphs': len(control['graphs']),
        'nodes': sum(len(g['nodes']) for g in control['graphs']),
        'edges': sum(len(g['edges']) for g in control['graphs']),
        'unresolved': sum(len(g['unresolved']) for g in control['graphs'])}

    data_scopes = set()
    for graph in data['graphs']:
        scope = graph['scope_id']
        if scope in data_scopes:
            issue('data', 'duplicate_scope', scope_id=scope)
        data_scopes.add(scope)
        vertices = controls.get(scope, {})
        if scope not in controls:
            issue('data', 'missing_control_scope', scope_id=scope)
        definitions = {r['node_id']: set(r['names']) for r in graph['definitions']}
        for nid in definitions:
            if nid not in vertices:
                issue('data', 'missing_definition_vertex', node_id=nid)
        edges('data', graph['def_use_edges'], vertices, vertices)
        for edge in graph['def_use_edges']:
            if edge['name'] not in definitions.get(edge['source'], set()):
                issue('data', 'definition_name_mismatch', node_id=edge['source'], name=edge['name'])
        for row in graph['unresolved_uses']:
            if row['node_id'] not in vertices:
                issue('data', 'missing_use_vertex', node_id=row['node_id'])
    metrics['data'] = {'graphs':len(data['graphs']),
        'edges':sum(len(g['def_use_edges']) for g in data['graphs']),
        'unresolved':sum(len(g['unresolved_uses']) for g in data['graphs'])}

    definitions = index('signals', signals['definitions'])
    references = {r['node_id']: r for r in signals['references']}
    for nid, ref in references.items():
        if nid not in ast_ids:
            issue('signals', 'missing_reference_anchor', node_id=nid)
        for target in ref['candidate_definitions']:
            if target not in definitions:
                issue('signals', 'missing_candidate', node_id=target)
    edges('signals', signals['edges'], references, definitions)
    for edge in signals['edges']:
        if references.get(edge['source'], {}).get('candidate_definitions') != [edge['target']]:
            issue('signals', 'candidate_edge_mismatch', node_id=edge['source'])
    metrics['signals'] = {'nodes':len(definitions), 'edges':len(signals['edges']),
                           'reference_statuses':dict(Counter(r['status'] for r in references.values()))}

    vertices = index('timing', timing['nodes'])
    edges('timing', timing['edges'], vertices, vertices)
    for edge in timing['edges']:
        ref = references.get(edge.get('reference_node_id'))
        if not ref or ref['candidate_definitions'] != [edge['target']]:
            issue('timing', 'candidate_edge_mismatch', node_id=edge.get('reference_node_id'))
    for row in timing['unresolved']:
        if row['source'] not in vertices or row['reference_node_id'] not in ast_ids:
            issue('timing', 'missing_unresolved_anchor', node_id=row['reference_node_id'])
    metrics['timing'] = {'nodes':len(vertices), 'edges':len(timing['edges']), 'unresolved':len(timing['unresolved'])}

    vertices = index('calls', calls['nodes'])
    edges('calls', calls['edges'], vertices, vertices)
    call_records = {c['node_id']: c for c in calls['calls']}
    for edge in calls['edges']:
        call = call_records.get(edge.get('call_node_id'))
        if not call or call['caller'] != edge['source'] or call['candidate_targets'] != [edge['target']]:
            issue('calls', 'candidate_edge_mismatch', node_id=edge.get('call_node_id'))
    for call in calls['calls']:
        if call['node_id'] not in ast_ids:
            issue('calls', 'missing_call_anchor', node_id=call['node_id'])
        if call['caller'] is not None and call['caller'] not in vertices:
            issue('calls', 'missing_caller', node_id=call['caller'])
        for target in call['candidate_targets']:
            if target not in vertices:
                issue('calls', 'missing_candidate', node_id=target)
    metrics['calls'] = {'nodes':len(vertices), 'edges':len(calls['edges']),
                         'call_statuses':dict(Counter(c['status'] for c in calls['calls']))}

    for name, graph, targets_key in (('resources', resources, 'resources'), ('databus', databus, 'configurations')):
        statements = index(name, graph['statements'])
        targets = index(name, graph[targets_key], anchored=False)
        for row in targets.values():
            if row['unit_id'] not in ast_ids:
                issue(name, 'missing_unit_anchor', node_id=row['unit_id'])
        edges(name, graph['edges'], statements, targets)
        for row in graph['unresolved']:
            if row['node_id'] not in ast_ids:
                issue(name, 'missing_unresolved_anchor', node_id=row['node_id'])
        metrics[name] = {'nodes':len(statements) + len(targets), 'edges':len(graph['edges']),
                         'unresolved':len(graph['unresolved'])}

    return {'schema':SCHEMA, 'status':'graph_integrity_consistent' if not issues else 'graph_integrity_issues',
            'issues':issues, 'issue_counts':dict(sorted(Counter(i['code'] for i in issues).items())),
            'graphs':metrics, 'execution_semantics_verified':False,
            'limitations':['Checks graph references and evidence anchors.',
                           'Candidate links do not establish runtime execution or binding.']}
