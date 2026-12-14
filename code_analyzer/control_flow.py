"""Provider-owned, intraprocedural control flow; never infer flow from source order.

GS-15 defines validation, revision binding and projection only. Language
providers must supply their own explicit transfer rules (GS-16/17).
"""
from collections.abc import Mapping
from copy import deepcopy
from hashlib import sha256
import json

from .language_providers.contracts import CONTROL_FLOW_SCHEMA, SYNTAX_TREE_SCHEMA

CONTROL_FLOW_ROLE = 'code_analyzer.control_flow'
NODE_KINDS = frozenset({'entry', 'exit', 'statement', 'condition', 'dispatch', 'call',
                        'handler', 'merge', 'loop_header', 'synthetic', 'unresolved'})
SYNTHETIC_KINDS = frozenset({'entry', 'exit', 'merge', 'synthetic', 'unresolved'})
EDGE_KINDS = frozenset({'entry', 'fallthrough', 'true', 'false', 'branch', 'case',
                        'loop_back', 'break', 'continue', 'return', 'raise', 'exception',
                        'jump', 'finally', 'resume', 'exit', 'unresolved'})
CERTAINTIES = frozenset({'static', 'candidate', 'unresolved'})


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _records(value, label):
    if not isinstance(value, list):
        raise ValueError(f'Control flow {label} must be a list')
    result = {}
    for record in value:
        if not isinstance(record, dict) or not _text(record.get('id')) or record['id'] in result:
            raise ValueError(f'Invalid or duplicate control flow {label} identity')
        result[record['id']] = record
    return result


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                             separators=(',', ':'), allow_nan=False).encode('ascii')).hexdigest()


def control_flow_projection(flow, tree, *, relative_path, source_revision):
    """Validate explicit provider records; return normalized evidence and a graph.

    ``source_revision`` is the exact existing syntax graph revision. CFG IDs
    are provider-owned and distinct from syntax IDs. Only real syntax anchors
    can supply source spans; synthetic nodes may have no navigation span.
    ``coverage`` describes the provider's model, not runtime execution or a
    claim that every language construct is supported.
    """
    if (not isinstance(flow, dict) or flow.get('schema') != CONTROL_FLOW_SCHEMA
            or not _text(relative_path) or not _text(source_revision)
            or flow.get('source_revision') != source_revision):
        raise ValueError('Control flow artifact does not match the syntax revision')
    if not isinstance(tree, Mapping) or tree.get('schema') != SYNTAX_TREE_SCHEMA:
        raise ValueError('Control flow requires a canonical syntax tree')
    syntax = _records(tree.get('nodes'), 'syntax anchor')
    analysis_kind, coverage = flow.get('analysis_kind'), flow.get('coverage')
    if analysis_kind not in ('static', 'candidate') or coverage not in ('supported_constructs', 'partial'):
        raise ValueError('Explicit control flow analysis kind and coverage are required')
    limits = flow.get('limitations')
    if not isinstance(limits, list) or any(not _text(item) for item in limits) or (coverage == 'partial' and not limits):
        raise ValueError('Partial control flow must describe its limitations')
    if not isinstance(flow.get('configuration'), dict):
        raise ValueError('Control flow configuration is required')
    regions = _records(flow.get('regions'), 'region')
    nodes = _records(flow.get('nodes'), 'node')
    edges = _records(flow.get('edges'), 'edge')
    if 'analysis_revision' in flow:
        raise ValueError('Control flow revision is assigned by the projection')
    if nodes.keys() & edges.keys():
        raise ValueError('Control flow node and edge identities overlap')
    for region in regions.values():
        if not _text(region.get('name')):
            raise ValueError('Control flow region name is required')
        for field, kind in (('entry_id', 'entry'), ('exit_id', 'exit')):
            endpoint_id = region.get(field)
            endpoint = nodes.get(endpoint_id) if _text(endpoint_id) else None
            if not endpoint or endpoint.get('kind') != kind or endpoint.get('region_id') != region['id']:
                raise ValueError('Control flow region must declare its own entry and exit')
        if region.get('syntax_id') is not None and (not _text(region['syntax_id']) or region['syntax_id'] not in syntax):
            raise ValueError('Control flow region syntax anchor is unknown')
    normalized_nodes = []
    for node in nodes.values():
        kind, region_id, anchor = node.get('kind'), node.get('region_id'), node.get('syntax_id')
        if not _text(kind) or kind not in NODE_KINDS or not _text(region_id) or region_id not in regions or not _text(node.get('name')):
            raise ValueError('Invalid control flow node kind, region or name')
        if kind in ('entry', 'exit') and regions[region_id][kind + '_id'] != node['id']:
            raise ValueError('Unexpected additional region entry or exit')
        if (anchor is None and kind not in SYNTHETIC_KINDS) or (anchor is not None and (not _text(anchor) or anchor not in syntax)):
            raise ValueError('Control flow node lacks a valid syntax anchor')
        if kind == 'unresolved' and coverage != 'partial':
            raise ValueError('Unresolved control flow requires partial coverage')
        original = syntax.get(anchor)
        span = deepcopy(original.get('navigation_span', original.get('span'))) if original is not None else None
        if span is not None:
            try:
                start, end = span['start']['offset'], span['end']['offset']
                a, b = original['span']['start']['offset'], original['span']['end']['offset']
                valid = type(start) is int and type(end) is int and 0 <= a <= start <= end <= b
            except (TypeError, KeyError):
                valid = False
            if not valid:
                raise ValueError('Invalid control flow syntax anchor span')
        # Never trust a producer-supplied span or certainty override for the
        # source viewer. Exact evidence comes from the already verified tree.
        normalized_nodes.append({**deepcopy(node), 'navigation_span': span,
                                 'span': span, 'span_quality': original.get('span_quality', 'syntax_anchor') if span is not None else 'context_only',
                                 'status': analysis_kind, 'parent_id': region_id})
    for edge in edges.values():
        source_id, target_id = edge.get('source'), edge.get('target')
        source = nodes.get(source_id) if _text(source_id) else None
        target = nodes.get(target_id) if _text(target_id) else None
        kind, certainty = edge.get('kind'), edge.get('certainty')
        anchors = edge.get('syntax_ids')
        if not source or not target or source['region_id'] != target['region_id']:
            raise ValueError('Control flow edges must connect nodes within one region')
        if source['kind'] in ('exit', 'unresolved') or target['kind'] == 'entry':
            raise ValueError('Invalid transfer at a control flow boundary')
        if not _text(kind) or kind not in EDGE_KINDS or not _text(certainty) or certainty not in CERTAINTIES or not _text(edge.get('evidence')):
            raise ValueError('Control flow requires a typed transfer and explicit evidence')
        if (not isinstance(anchors, list) or any(not isinstance(a, str) or a not in syntax for a in anchors)
                or len(set(anchors)) != len(anchors)):
            raise ValueError('Unknown or duplicate control flow edge syntax anchor')
        if not anchors and source['kind'] not in SYNTHETIC_KINDS and target['kind'] not in SYNTHETIC_KINDS:
            raise ValueError('Transfer between source records requires syntax evidence')
        if analysis_kind == 'candidate' and certainty == 'static':
            raise ValueError('Candidate analysis cannot assert static transfers')
        if (kind == 'unresolved' or certainty == 'unresolved' or target['kind'] == 'unresolved') and not (
                kind == 'unresolved' and certainty == 'unresolved' and target['kind'] == 'unresolved' and coverage == 'partial'):
            raise ValueError('Unresolved transfer must identify an explicit partial boundary')
    artifact = deepcopy(flow)
    artifact['nodes'] = normalized_nodes
    # The projection is bound to both the input syntax revision and the exact
    # CFG contract/configuration. This does not modify the source fingerprint.
    revision = _digest([relative_path, artifact])
    artifact['analysis_revision'] = revision
    palette = {'entry': ('#e9f6f2', '#4e9b87'), 'exit': ('#e9f6f2', '#4e9b87'),
               'condition': ('#fff7e8', '#ae7c28'), 'unresolved': ('#fce9e9', '#b45353'),
               'merge': ('#f0edfc', '#8c81bf')}
    graph_nodes, graph_edges = [], []
    region_columns = {rid: i for i, rid in enumerate(regions)}
    region_offsets = dict.fromkeys(regions, 0)
    for node in normalized_nodes:
        rid, kind = node['region_id'], node['kind']
        offset = region_offsets[rid]; region_offsets[rid] += 1
        fill, stroke = palette.get(kind, ('#e9f4fc', '#578bb0'))
        graph_nodes.append({'id': node['id'], 'label': node['name'], 'kind': kind, 'group': rid,
                            'position': {'x': 170 + 370 * region_columns[rid], 'y': 70 + 100 * offset},
                            'presentation': {'fill': fill, 'stroke': stroke,
                                             'tooltip': f"{regions[rid]['name']} — {kind}: {node['name']}"}})
    for edge in edges.values():
        certainty = edge['certainty']
        graph_edges.append({'id': edge['id'], 'source': edge['source'], 'target': edge['target'],
                            'kind': 'control_' + edge['kind'], 'label': edge['kind'].replace('_', ' ') + ' — ' + certainty,
                            'directed': True, 'traceable': False,
                            'presentation': {'stroke': '#748da8' if certainty == 'static' else '#ae7c28',
                                             'dashed': certainty != 'static'}})
    graph = {'schema': 'pah-shared.graph-view@1', 'view_id': f'code-analyzer:control-flow:{revision}',
             'source_revision': revision, 'graph_role': CONTROL_FLOW_ROLE,
             'title': f'{relative_path} — {analysis_kind} control flow ({coverage.replace("_", " ")}); not execution evidence',
             'nodes': graph_nodes, 'edges': graph_edges,
             'display': {'layout': 'recorded', 'coverage': {'scope': 'exhaustive',
                         'total_nodes': len(graph_nodes), 'total_edges': len(graph_edges)}}}
    return artifact, graph


def attach_control_flow(response, flow):
    """Extend a server-produced source response, without changing its syntax.

    No public endpoint accepts user-supplied CFG records. Future language
    producers call this adapter with their explicit model.
    """
    snapshot = response['snapshot']
    artifact = snapshot['provider_artifact']
    if 'control_flow' in artifact or 'control_flow_view' in response:
        raise ValueError('Control flow is already attached')
    normalized, graph = control_flow_projection(flow, artifact['structural_ast'],
        relative_path=snapshot['relative_path'], source_revision=response['ast_graph_view']['source_revision'])
    return {**response, 'snapshot': {**snapshot, 'provider_artifact': {**artifact, 'control_flow': normalized}},
            'control_flow_view': graph}
