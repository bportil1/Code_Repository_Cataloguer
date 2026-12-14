"""File-level presentation of a group artifact, not a second analysis or index.

Every reviewed member is visible (including failed/stale members). Directional
file pairs summarize only the existing cross-file candidate edges. The detailed
lens and its original evidence remain the authority for each candidate.
"""
from collections import defaultdict
from hashlib import sha256
from math import isqrt
import json


def _id(*parts):
    return 'system:' + sha256(json.dumps(parts, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()


def system_graph_view(files, graphs, revision, *, complete, candidates):
    nodes, edges, evidence = [], [], []
    ids = {}
    columns = max(1, isqrt(len(files)))
    for i, row in enumerate(files):
        sid, status = row['source_id'], row['status']
        if sid in ids:
            raise ValueError('Duplicate group source identity')
        nid = ids[sid] = _id('file', sid)
        color = {'analyzed': ('#e9f6f2', '#4e9b87'), 'failed': ('#fce9e9', '#b45353'),
                 'stale': ('#fff7e8', '#ae7c28')}[status]
        nodes.append({'id': nid, 'label': row['path'], 'kind': 'source_file', 'group': status,
                      'position': {'x': 170 + (i % columns) * 360, 'y': 80 + (i // columns) * 160},
                      'presentation': {'fill': color[0], 'stroke': color[1], 'value_text': status,
                                       'tooltip': f"{row['path']} — {status}"}})
        evidence.append({'id': nid, 'kind': 'file', 'source_id': sid, 'local_id': None})
    candidate_entry = graphs.get('graph_view', {})
    pairs = defaultdict(list)
    for record in candidate_entry.get('evidence', []):
        if record['kind'] == 'cross_file_edge':
            cross = record['cross_file_record']
            pairs[(cross['reference']['source_id'], cross['target']['source_id'])].append(record['id'])
    for dep in (candidates or {}).get('file_dependencies', []):
        pair = (dep['source_id'], dep['target_id'])
        candidate_ids = pairs.pop(pair, [])
        if len(candidate_ids) != dep['candidate_edge_count'] or not candidate_ids:
            raise ValueError('File pair differs from detailed candidate evidence')
        eid = _id('pair', *pair)
        edges.append({'id': eid, 'source': ids[pair[0]], 'target': ids[pair[1]],
                      'kind': 'candidate_file_pair', 'label': f"{len(candidate_ids)} candidate links",
                      'directed': True, 'traceable': False,
                      'presentation': {'stroke': '#9a6a12', 'dashed': True}})
        evidence.append({'id': eid, 'kind': 'file_pair', 'source_id': pair[0], 'local_id': None,
                         'file_pair': dep, 'candidate_edge_ids': candidate_ids})
    if pairs:
        raise ValueError('Unrepresented file pair evidence')
    return {'graph_view': {'schema': 'pah-shared.graph-view@1',
                           'view_id': f'code-analyzer:system:{revision}', 'source_revision': revision,
                           'graph_role': 'code_analyzer.group_system',
                           'title': 'Reviewed files and candidate links — ' + ('complete' if complete else 'partial') + ' group',
                           'nodes': nodes, 'edges': edges,
                           'display': {'layout': 'recorded', 'coverage': {'scope': 'exhaustive',
                                       'total_nodes': len(nodes), 'total_edges': len(edges)}}},
            'evidence': evidence}
