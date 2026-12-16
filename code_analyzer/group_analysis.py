"""Repository-scoped, read-only aggregation of provider-owned source artifacts.

Cross-file associations are explicitly unverified candidates. IDs identify occurrences within a
source and lens namespace; the analysis revision binds their content. Source
verification is sequential, not an atomic multi-file filesystem snapshot.
"""
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from hashlib import sha256
from multiprocessing import get_context
import os
import json
from pathlib import Path

from .language_providers.inventory import resolve_source_scope
from .language_providers.navigation import SourceChangedError, verify_source_revision
from .language_providers._atlas_engine.dialect import analysis_config_from_dialect
from .source_analysis import atlas_syntax_response, python_syntax_response
from .atlas_group_resolution import POLICY, resolve_group_candidates
from .atlas_standard_group import POLICY as STANDARD_POLICY
from .language_providers._atlas_engine.standard_profiles import require_standard_profile
from .group_graph_presentation import system_graph_view
from .relationship_evidence import build_relationship_evidence
from .analysis_snapshot import group_revision, build_analysis_snapshot

SCHEMA = 'code-analyzer.group-analysis@1'
LENSES = {'ast_graph_view': 'syntax', 'source_sequence_view': 'syntax', 'graph_view': 'candidate',
          'control_flow_view': 'control-flow'}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                             separators=(',', ':'), allow_nan=False).encode('ascii')).hexdigest()


def _local_identity(source_id, namespace, kind, local_id):
    # JSON-encoded components keep the identity unambiguous even for arbitrary
    # source paths or provider IDs containing punctuation.
    return json.dumps([source_id, namespace, kind, local_id], ensure_ascii=True, separators=(',', ':'))


def aggregate_graph(files, lens, revision):
    namespace = LENSES[lens]
    nodes, edges, evidence = [], [], []
    y = 70
    for row in files:
        if row['status'] != 'analyzed':
            continue
        view = row['analysis'].get(lens)
        if view is None:
            continue
        sid = row['source_id']
        mapping = {}
        for node in view['nodes']:
            local_id = node['id']
            if local_id in mapping:
                raise ValueError('Duplicate graph node within source')
            mapping[local_id] = _local_identity(sid, namespace, 'node', local_id)
        # Separate each file visually, with an explicit containment root. A
        # file edge means membership only, never dependency or execution.
        file_id = _local_identity(sid, namespace, 'file', '')
        nodes.append({'id': file_id, 'label': row['path'], 'kind': 'source_file',
                      'group': 'source_file', 'position': {'x': 40, 'y': y},
                      'presentation': {'fill': '#f0f2f4', 'stroke': '#64748b'}})
        evidence.append({'id': file_id, 'source_id': sid, 'kind': 'file', 'local_id': None})
        incoming = {edge['target'] for edge in view['edges']} if lens == 'ast_graph_view' else set()
        max_y = y
        for node in view['nodes']:
            pos = node['position']
            nid = mapping[node['id']]
            nodes.append({**node, 'id': nid, 'position': {'x': pos['x'] + 250, 'y': pos['y'] + y}})
            max_y = max(max_y, pos['y'] + y)
            evidence.append({'id': nid, 'source_id': sid, 'kind': 'node', 'local_id': node['id']})
            # Syntax roots and control-flow region entries only; candidate and
            # sequence lenses attach all nodes so every candidate is discoverable.
            if (node['kind'] == 'entry' if lens == 'control_flow_view' else node['id'] not in incoming):
                eid = _local_identity(sid, namespace, 'membership', node['id'])
                edges.append({'id': eid, 'source': file_id, 'target': nid, 'kind': 'file_contains',
                              'label': 'file contains', 'directed': True, 'traceable': False})
                evidence.append({'id': eid, 'source_id': sid, 'kind': 'membership', 'local_id': node['id']})
        seen = set()
        for edge in view['edges']:
            local_id = edge['id']
            if local_id in seen or edge['source'] not in mapping or edge['target'] not in mapping:
                raise ValueError('Invalid source-local graph relationship')
            seen.add(local_id)
            eid = _local_identity(sid, namespace, 'edge', local_id)
            edges.append({**edge, 'id': eid, 'source': mapping[edge['source']],
                          'target': mapping[edge['target']], 'traceable': False})
            evidence.append({'id': eid, 'source_id': sid, 'kind': 'edge', 'local_id': local_id})
        y = max_y + 180
    return {'graph_view': {'schema': 'pah-shared.graph-view@1',
                           'view_id': f'code-analyzer:group:{lens}:{revision}',
                           'source_revision': revision, 'graph_role': f'code_analyzer.group_{lens}',
                           'title': ('Combined provider control flow — available files only; file membership is not a transfer; not execution evidence'
                                     if lens == 'control_flow_view' else
                                     'Combined file graphs — no cross-file semantic or execution claims'),
                           'nodes': nodes, 'edges': edges,
                           'display': {'layout': 'recorded', 'coverage': {'scope': 'exhaustive',
                                       'total_nodes': len(nodes), 'total_edges': len(edges)}}},
            'evidence': evidence}


def _attach_cross_file_candidates(entry, candidates):
    view = entry['graph_view']
    nodes = {node['id'] for node in view['nodes']}
    for outcome in candidates['references']:
        source = outcome['reference']
        source_node = _local_identity(source['source_id'], 'candidate', 'node', source['local_id'])
        for target in outcome['targets']:
            target_node = _local_identity(target['source_id'], 'candidate', 'node', target['local_id'])
            if source_node not in nodes or target_node not in nodes:
                raise ValueError('Cross-file candidate endpoint absent from graph')
            eid = _local_identity(source['source_id'], 'candidate', 'cross_file_edge',
                                  [source['local_id'], target['source_id'], target['local_id']])
            view['edges'].append({'id': eid, 'source': source_node, 'target': target_node,
                'kind': 'candidate_cross_file_reference', 'label': 'cross-file candidate — ' + outcome['status'].replace('_', ' '),
                'directed': True, 'traceable': False, 'presentation': {'stroke': '#9a6a12', 'dashed': True}})
            entry['evidence'].append({'id': eid, 'source_id': source['source_id'], 'kind': 'cross_file_edge',
                'local_id': source['local_id'], 'cross_file_record': {'reference': source, 'target': target,
                    'status': outcome['status'], 'policy': candidates['policy'], 'coverage': candidates['coverage'],
                    'semantic_status': 'unverified', 'execution_semantics': 'unknown'}})
    view['title'] = ('Combined IEEE ATLAS candidate graph — explicit GLOBAL/EXTERNAL identity candidates'
                     if candidates['policy'] == STANDARD_POLICY else 'Combined ATLAS candidate graph — cross-file lexical candidates') + ', not verified dependencies or execution'
    view['display']['coverage']['total_edges'] = len(view['edges'])


def _analyze_member(member, base, language, config, repository_id):
    """Read-only worker; no group graph assembly or index writes."""
    path = member['path']
    row = {**member, 'source_id': _digest([repository_id, member['provider_id'], path])}
    try:
        response = atlas_syntax_response(path, base, config) if language == 'atlas' else python_syntax_response(path, base)
        snapshot = response['snapshot']
        if (snapshot['relative_path'], snapshot['language'], snapshot['provider_id']) != (path, language, member['provider_id']):
            raise ValueError('Provider returned a mismatched source identity')
        row.update(status='analyzed', analysis=response, source_sha256=snapshot['source_sha256'])
    except (ValueError, OSError, RecursionError, OverflowError) as exc:
        row.update(status='failed', error=str(exc))
    return row


def _available_cpu_count():
    # Respect process affinity where supported; this is resource sizing only.
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def _analyze_members(members, base, language, config, repository_id, workers):
    count = min(workers, len(members), _available_cpu_count())
    if count <= 1:
        return [_analyze_member(m, base, language, config, repository_id) for m in members]
    # Spawn instead of forking a potentially multithreaded web server. Bound
    # outstanding work to the worker count; retain every result in manifest
    # order regardless of completion order. Execution settings do not change
    # the scientific artifact or its revision.
    rows = [None] * len(members)
    remaining = iter(enumerate(members))
    try:
        with ProcessPoolExecutor(max_workers=count, mp_context=get_context('spawn')) as pool:
            pending = {}

            def submit_next():
                item = next(remaining, None)
                if item is not None:
                    ordinal, member = item
                    future = pool.submit(_analyze_member, member, base, language, config, repository_id)
                    pending[future] = ordinal

            for _ in range(count):
                submit_next()
            while pending:
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    rows[pending.pop(future)] = future.result()
                    submit_next()
    except BrokenProcessPool as exc:
        raise ValueError('Parallel source analysis worker failed; review resources and retry explicitly') from exc
    return rows


def analyze_source_group(root, request, *, extra_excludes=(), use_gitignore=True):
    if (not isinstance(request, dict) or set(request) - {'scope', 'selection_id', 'dialect', 'cross_file_policy', 'workers'}
            or not isinstance(request.get('selection_id'), str)):
        raise ValueError('Expected a reviewed scope and selection ID')
    workers = request.get('workers', 1)
    if type(workers) is not int or workers < 1:
        raise ValueError('workers must be a positive integer')
    base = Path(root).resolve(strict=True)
    extra_excludes = tuple(sorted(set(extra_excludes or ())))
    options = dict(extra_excludes=extra_excludes, use_gitignore=use_gitignore)
    manifest = resolve_source_scope(base, request.get('scope'), **options)
    if manifest['selection_id'] != request['selection_id']:
        raise SourceChangedError('Scope membership changed; resolve and review again')
    language = manifest['scope']['language']
    if language != 'atlas' and 'dialect' in request:
        raise ValueError('ATLAS parser settings do not apply to Python')
    if 'dialect' in request and not isinstance(request['dialect'], dict):
        raise ValueError('dialect must be an object')
    config = analysis_config_from_dialect(request.get('dialect')) if language == 'atlas' else None
    # A configured reference vocabulary is explicit opt-in to candidate
    # matching. Callers can disable matching independently for group analysis.
    backend = (require_standard_profile(config.standard_profile).backend
               if config is not None and config.standard_profile is not None else None)
    supported_policy = backend.group_policy() if backend is not None else POLICY
    default_policy = (supported_policy if backend is not None or config and config.symbols.reference_introducers
                      else 'disabled')
    policy = request.get('cross_file_policy', default_policy)
    if policy not in ('disabled', supported_policy) or (language != 'atlas' and policy != 'disabled'):
        raise ValueError('Invalid ATLAS cross-file candidate policy')
    repository_id = _digest(str(base))
    files = _analyze_members(manifest['files'], base, language, config, repository_id, workers)
    # Recheck all successful files at the end; retain historical evidence, but
    # exclude stale files from the combined graphs and report them explicitly.
    for row in files:
        if row['status'] == 'analyzed':
            try:
                verify_source_revision(row['path'], base, row['source_sha256'])
            except (ValueError, OSError) as exc:
                row.update(status='stale', error=str(exc))
    try:
        membership_current = resolve_source_scope(base, manifest['scope'], **options)['selection_id'] == manifest['selection_id']
    except (ValueError, OSError):
        membership_current = False
    flow_revisions = [(r['source_id'], r['analysis']['control_flow_view']['source_revision'])
                      for r in files if r['status'] == 'analyzed' and 'control_flow_view' in r['analysis']]
    revision = group_revision(repository_id=repository_id, manifest=manifest,
        scan_options=[list(extra_excludes), use_gitignore], dialect=request.get('dialect'),
        policy=policy, membership_current=membership_current, files=files)
    graphs = {lens: aggregate_graph(files, lens, revision) for lens in LENSES
              if (lens != 'graph_view' or language == 'atlas')
              and (lens != 'control_flow_view' or flow_revisions)}
    counts = {status: sum(row['status'] == status for row in files) for status in ('analyzed', 'failed', 'stale')}
    complete = membership_current and counts['analyzed'] == manifest['file_count']
    candidates = None
    if policy != 'disabled':
        candidates = (backend.resolve_group if backend is not None else resolve_group_candidates)(files, complete=complete)
        _attach_cross_file_candidates(graphs['graph_view'], candidates)
    result = {'schema': SCHEMA, 'repository_id': repository_id, 'manifest': manifest,
            'analysis_revision': revision, 'membership_current': membership_current,
            'scan_options': [list(extra_excludes), use_gitignore], 'dialect': request.get('dialect'),
            'files': files, 'counts': counts, 'graphs': graphs,
            **({'control_flow_coverage': {'files_with_model': len(flow_revisions),
                'files_in_scope': len(files), 'partial_models': sum(
                    r['analysis']['snapshot']['provider_artifact']['control_flow']['coverage'] == 'partial'
                    for r in files if r['status'] == 'analyzed' and 'control_flow_view' in r['analysis'])}} if flow_revisions else {}),
            'system_graph': system_graph_view(files, graphs, revision, complete=complete, candidates=candidates),
            'complete': complete, 'cross_file_policy': policy,
            'cross_file_candidates': candidates, 'cross_file_resolution': candidates is not None,
            'relationship_evidence': build_relationship_evidence(files, revision=revision, complete=complete,
                                                                 cross_candidates=candidates), 'atomic_snapshot': False}
    result['analysis_snapshot'] = build_analysis_snapshot(result)
    return result


def analyze_and_index_group(index, request):
    """Analyze locally; a persistence failure never discards the parsed result."""
    result = analyze_source_group(index.root, request, extra_excludes=index.extra_excludes,
                                  use_gitignore=index.use_gitignore)
    try:
        result['source_index'] = index.record_group(result)
    except (ValueError, OSError, RecursionError, OverflowError) as exc:
        result['source_index'] = {'state': 'failed', 'error': str(exc)}
    return result
