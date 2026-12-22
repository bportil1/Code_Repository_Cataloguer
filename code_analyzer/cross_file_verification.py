"""Verify retained group candidate links without resolving new names."""
from collections import Counter

SCHEMA = 'code-analyzer.cross-file-verification@1'


def verify_cross_file_group(group):
    issues = []

    def issue(code, **details):
        issues.append({'code': code, **details})

    files = {}
    for row in group['files']:
        sid = row['source_id']
        if sid in files:
            issue('duplicate_source', source_id=sid)
        files[sid] = row
        if row['status'] == 'analyzed':
            snapshot = row['analysis']['snapshot']
            view = row['analysis']['source_view']
            if (snapshot['relative_path'] != row['path'] or view['relative_path'] != row['path']
                    or snapshot['source_sha256'] != row['source_sha256']
                    or view['source_sha256'] != row['source_sha256']):
                issue('source_identity_mismatch', source_id=sid)

    entry = group['graphs'].get('graph_view', {})
    view = entry.get('graph_view', {})
    evidence = {e['id']: e for e in entry.get('evidence', [])}
    nodes = {n['id']: n for n in view.get('nodes', [])}
    edges = {e['id']: e for e in view.get('edges', [])}
    if view and view['source_revision'] != group['analysis_revision']:
        issue('graph_revision_mismatch')
    if len(evidence) != len(entry.get('evidence', [])) or len(nodes) != len(view.get('nodes', [])) or len(edges) != len(view.get('edges', [])):
        issue('duplicate_graph_identity')
    local_nodes = {}
    for sid, row in files.items():
        if row['status'] == 'analyzed':
            local_nodes[sid] = {n['id'] for n in row['analysis'].get('graph_view', {}).get('nodes', [])}
    for nid in nodes:
        mapping = evidence.get(nid, {})
        if mapping.get('kind') == 'node' and mapping.get('local_id') not in local_nodes.get(mapping.get('source_id'), set()):
            issue('missing_local_node', graph_id=nid)

    candidates = group.get('cross_file_candidates')
    expected, actual = Counter(), Counter()
    pairs = Counter()

    def endpoint(ep):
        sid = ep['source_id']
        row = files.get(sid)
        if not row or row['status'] != 'analyzed':
            issue('unavailable_endpoint', source_id=sid)
            return
        if ep['path'] != row['path'] or ep['source_sha256'] != row['source_sha256']:
            issue('endpoint_identity_mismatch', source_id=sid, local_id=ep['local_id'])
        if ep['local_id'] not in local_nodes.get(sid, set()):
            issue('endpoint_node_missing', source_id=sid, local_id=ep['local_id'])
        span = ep.get('span')
        if span:
            a, b = span['start']['offset'], span['end']['offset']
            if not 0 <= a <= b <= len(row['analysis']['source_view']['text']):
                issue('endpoint_span_invalid', source_id=sid, local_id=ep['local_id'])

    def key(a, b, status):
        return (a['source_id'], a['local_id'], b['source_id'], b['local_id'], status)

    for outcome in (candidates or {}).get('references', []):
        source = outcome['reference']
        endpoint(source)
        for target in outcome['targets']:
            endpoint(target)
            if source['source_id'] == target['source_id']:
                issue('cross_file_same_source', source_id=source['source_id'])
            expected[key(source, target, outcome['status'])] += 1

    cross_ids = {}
    for eid, mapping in evidence.items():
        if mapping['kind'] != 'cross_file_edge':
            continue
        cross = mapping['cross_file_record']
        source, target = cross['reference'], cross['target']
        if candidates and (cross.get('policy') != candidates['policy'] or cross.get('coverage') != candidates['coverage']):
            issue('cross_policy_mismatch', graph_id=eid)
        actual[key(source, target, cross['status'])] += 1
        pairs[(source['source_id'], target['source_id'])] += 1
        cross_ids[eid] = (source['source_id'], target['source_id'])
        edge = edges.get(eid)
        if not edge:
            issue('cross_edge_missing', graph_id=eid)
            continue
        for side, ep in (('source', source), ('target', target)):
            mapped = evidence.get(edge[side], {})
            if (edge[side] not in nodes or mapped.get('kind') != 'node'
                    or (mapped.get('source_id'), mapped.get('local_id')) != (ep['source_id'], ep['local_id'])):
                issue('cross_endpoint_mismatch', graph_id=eid, side=side)
    if expected != actual:
        issue('candidate_edge_count_mismatch', missing=sum((expected-actual).values()),
              extra=sum((actual-expected).values()))

    declared_pairs = Counter()
    for dep in (candidates or {}).get('file_dependencies', []):
        pair = (dep['source_id'], dep['target_id'])
        declared_pairs[pair] += dep['candidate_edge_count']
    if declared_pairs != pairs:
        issue('file_dependency_mismatch')

    system = group['system_graph']
    if system['graph_view']['source_revision'] != group['analysis_revision']:
        issue('system_revision_mismatch')
    sys_nodes = {n['id'] for n in system['graph_view']['nodes']}
    sys_edges = {e['id']: e for e in system['graph_view']['edges']}
    sys_map = {e['id']: e for e in system['evidence']}
    file_ids = [e['source_id'] for e in sys_map.values() if e['kind'] == 'file']
    if Counter(file_ids) != Counter(files.keys()):
        issue('system_file_coverage_mismatch')
    covered = Counter()
    covered_ids = Counter()
    for eid, mapping in sys_map.items():
        if mapping['kind'] != 'file_pair':
            continue
        dep = mapping['file_pair']
        pair = (dep['source_id'], dep['target_id'])
        covered[pair] += len(mapping['candidate_edge_ids'])
        edge = sys_edges.get(eid)
        if not edge:
            issue('system_pair_missing', graph_id=eid)
        else:
            for side, sid in zip(('source', 'target'), pair):
                nid = edge[side]
                if nid not in sys_nodes or sys_map.get(nid, {}).get('source_id') != sid:
                    issue('system_endpoint_mismatch', graph_id=eid, side=side)
        for cid in mapping['candidate_edge_ids']:
            covered_ids[cid] += 1
            if cross_ids.get(cid) != pair:
                issue('system_candidate_mismatch', graph_id=eid, candidate_id=cid)
    if covered != pairs or covered_ids != Counter(cross_ids.keys()):
        issue('system_pair_coverage_mismatch')

    return {'schema': SCHEMA, 'analysis_revision': group['analysis_revision'],
            'status': 'integrity_issues' if issues else 'consistent' if candidates is not None else 'resolution_unavailable',
            'policy': group.get('cross_file_policy'), 'coverage': (candidates or {}).get('coverage'),
            'counts': {'files':len(files), 'candidate_edges':sum(actual.values()), 'file_pairs':len(pairs)},
            'issues': issues, 'semantic_linkage_verified':False,
            'limitations':['Checks retained evidence consistency only.',
                           'Cross-file resolution may be disabled for the selected dialect.',
                           'No visibility, type compatibility or runtime binding is established.']}


def verify_cross_file_snapshot(index, revision, *, snapshot_id, allow_historical=False):
    """Check the retained snapshot and index in one read transaction."""
    from .provider_index import _revision, _load_snapshot, _audit_loaded_snapshot
    _revision(revision)
    _revision(snapshot_id)
    if type(allow_historical) is not bool:
        raise ValueError('Historical flag must be boolean')
    with index._read() as conn:
        loaded = _load_snapshot(index, conn, revision, allow_historical=allow_historical)
        audit = _audit_loaded_snapshot(index, conn, loaded, snapshot_id=snapshot_id, diagnostic_limit=0)
        report = verify_cross_file_group(loaded['group'])
    return {**report, 'snapshot_id':snapshot_id, 'source_status':audit['status'],
            'index_consistent':True, 'atomic_source_snapshot':False}
