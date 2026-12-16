"""Common relationship evidence over retained, revision-bound provider artifacts.

Occurrences, candidate matches and modeled transfers are different claims.
No source is read, no names are linked anew, and no structural/source-order
edges are interpreted as semantic dependencies or observed execution.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json

SCHEMA = 'code-analyzer.relationship-evidence@1'


def _identity(parts):
    return sha256(json.dumps(parts, ensure_ascii=True, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode('ascii')).hexdigest()


def _endpoint(row, lens, record, *, local_id=None, name=None):
    local_id = local_id if local_id is not None else record['id']
    namespace = {'ast_graph_view': 'syntax', 'graph_view': 'candidate',
                 'control_flow_view': 'control-flow'}[lens]
    return {'source_id': row['source_id'], 'path': row['path'],
            'language': row['language'], 'provider_id': row['provider_id'],
            'source_sha256': row['source_sha256'],
            'lens': lens, 'local_id': local_id,
            'graph_node_id': json.dumps([row['source_id'], namespace, 'node', local_id],
                                        ensure_ascii=True, separators=(',', ':')),
            'name': name if name is not None else record.get('name', record.get('kind')),
            'span': record.get('navigation_span', record.get('span')),
            'span_quality': record.get('span_quality', 'provider_span')}


def build_relationship_evidence(files, *, revision, complete, cross_candidates=None):
    """Preserve every supported occurrence and alternative, with no arbitrary caps."""
    records, file_coverage = [], []
    by_source = {row['source_id']: row for row in files if row['status'] == 'analyzed'}
    cross = {} if cross_candidates is None else {
        (r['reference']['source_id'], r['reference']['local_id']): r for r in cross_candidates['references']}
    for row in files:
        if row['status'] != 'analyzed':
            file_coverage.append({'source_id': row['source_id'], 'status': row['status']})
            continue
        response = row['analysis']
        artifact = response['snapshot']['provider_artifact']
        tree = artifact['structural_ast']
        syntax = {n['id']: n for n in tree['nodes']}
        children = defaultdict(dict)
        for node in syntax.values():
            if node.get('field') is not None:
                children[node['parent_id']][(node['field'], node['field_index'])] = node
        flow = artifact.get('control_flow')
        file_coverage.append({'source_id': row['source_id'], 'status': 'analyzed',
                              'syntax_diagnostic_count': len(tree.get('diagnostics', [])),
                              'provider_diagnostic_count': len(artifact.get('diagnostics', [])),
                              'control_flow_coverage': flow['coverage'] if flow else 'not_available'})

        def emit(kind, source, targets, *, status, basis, detail, qualifier='', facets=()):
            records.append({'id': _identity([source['source_id'], source['lens'], source['local_id'], kind, qualifier]),
                            'kind': kind, 'facets': list(facets), 'source': source, 'targets': targets,
                            'status': status, 'basis': basis, 'detail': detail,
                            'semantic_status': 'unverified', 'execution_observed': False})

        if row['language'] == 'python':
            def ep(node):
                return _endpoint(row, 'ast_graph_view', node)
            for node in syntax.values():
                kind, fields = node['kind'], node.get('fields', {})
                child = children.get(node['id'], {})
                if kind in ('FunctionDef', 'AsyncFunctionDef', 'ClassDef'):
                    emit('declaration', ep(node), [], status='syntax_occurrence', basis='python_native_ast',
                         detail={'declaration_kind': kind, 'name': node['name']})
                elif kind == 'Call':
                    callee = child.get(('func', None))
                    if callee is None:
                        raise ValueError('Native call lacks a callee syntax anchor')
                    emit('call', ep(node), [ep(callee)], status='syntax_target_only', basis='python_native_ast',
                         detail={'target_role': 'callee_expression', 'binding_resolved': False})
                elif kind in ('Name', 'Attribute'):
                    context = child.get(('ctx', None), {}).get('kind')
                    emit('reference', ep(node), [], status='syntax_occurrence', basis='python_native_ast',
                         detail={'context': context, 'binding_resolved': False})
                elif kind in ('Import', 'ImportFrom'):
                    for (field, index), alias in child.items():
                        if field != 'names' or alias['kind'] != 'alias':
                            continue
                        af = alias['fields']
                        emit('dependency', ep(alias), [], status='syntax_occurrence', basis='python_import_syntax',
                             detail={'import_kind': kind, 'module': fields.get('module') if kind == 'ImportFrom' else af['name'],
                                     'level': fields.get('level', 0), 'imported_name': af['name'],
                                     'alias': af.get('asname'), 'binding_resolved': False,
                                     'statement_local_id': node['id']})
        elif row['language'] == 'atlas':
            symbols = {s['symbol_id']: s for s in artifact['symbols']}
            for sid, symbol in symbols.items():
                emit('declaration', _endpoint(row, 'graph_view', symbol, local_id=sid), [],
                     status='candidate_occurrence', basis=symbol['recognition'], detail=symbol)
            for ref in artifact['references']:
                rid = ref['reference_id']
                source = _endpoint(row, 'graph_view', ref, local_id=rid)
                targets = [_endpoint(row, 'graph_view', symbols[sid], local_id=sid) for sid in ref['target_symbol_ids']]
                outcome = cross.get((row['source_id'], rid))
                external = [] if outcome is None else outcome['targets']
                targets.extend(_endpoint(by_source[t['source_id']], 'graph_view', t, local_id=t['local_id']) for t in external)
                status = ref['resolution']
                if outcome is not None and outcome['status'] not in ('ineligible', 'local_candidates_present'):
                    status = outcome['status']
                facets = ['cross_file_dependency_candidate'] if external else []
                kind = 'resource_association' if ref['kind_hint'] == 'resource' else 'reference'
                if ref['recognition'] == 'opt_in_reference_introducer' and ref['kind_hint'] in ('procedure', 'test'):
                    # Typed reference rules are not proof of invocation. Only
                    # the explicit illustrative call heads get the call label.
                    if (ref.get('introducer') or '').upper() in ('CALL', 'RUN TEST'):
                        kind = 'call'
                    facets.append('typed_procedure_or_test_reference')
                emit(kind, source, targets, status=status, basis=ref['recognition'], facets=facets,
                     detail={'reference': ref, 'cross_file_outcome': outcome,
                             'target_role': 'declaration_candidate', 'binding_resolved': False})
            standard = artifact.get('standard_symbol_evidence')
            if standard is not None and artifact['configuration']['standard_profile']['profile_revision'] >= 9:
                graph_nodes = {n['id']: n for n in artifact['graph']['nodes']}
                for symbol in standard['symbols']:
                    sid = symbol['id']
                    source = _endpoint(row, 'graph_view', graph_nodes[sid])
                    emit('declaration', source, [], status=symbol['status'],
                         basis='ieee_declaration_candidate', detail=symbol)
                    outcome = cross.get((row['source_id'], sid))
                    if outcome is not None:
                        targets = [_endpoint(by_source[t['source_id']], 'graph_view', t, local_id=t['local_id'])
                                   for t in outcome['targets']]
                        emit('dependency', source, targets, status=outcome['status'],
                             basis='ieee_explicit_external_global', detail=outcome,
                             facets=['cross_file_dependency_candidate'] if targets else [])
                for dep in artifact['standard_transfer_evidence']['dependencies']:
                    source = _endpoint(row, 'graph_view', graph_nodes[dep['source_statement_id']])
                    target = _endpoint(row, 'graph_view', graph_nodes[dep['target_symbol_id']])
                    emit('call' if dep['kind']=='procedure_call_candidate' else 'dependency', source, [target],
                         status=dep['status'], basis='ieee_source_local_candidate', detail=dep,
                         qualifier=dep['id'])
        else:
            raise ValueError('Unsupported relationship evidence provider')
        if flow:
            nodes = {n['id']: n for n in flow['nodes']}
            for edge in flow['edges']:
                emit('control_transfer', _endpoint(row, 'control_flow_view', nodes[edge['source']]),
                     [_endpoint(row, 'control_flow_view', nodes[edge['target']])],
                     status=edge['certainty'], basis='provider_control_flow', qualifier=edge['id'],
                     detail={'edge': edge, 'analysis_kind': flow['analysis_kind'], 'coverage': flow['coverage'],
                             'control_flow_revision': flow['analysis_revision']})
    if len({r['id'] for r in records}) != len(records):
        raise ValueError('Duplicate relationship occurrence identity')
    return {'schema': SCHEMA, 'analysis_revision': revision,
            'scope_coverage': 'complete' if complete else 'partial', 'file_coverage': file_coverage,
            'limitations': ['Relationship inventory covers supported provider evidence, not complete language semantics.',
                            'Python names and imports are not bound to declarations or resolved modules.',
                            'ATLAS matches are configured candidates, not verified bindings or dependencies.',
                            'Control transfers are modeled, not observed; source-order and membership edges are excluded.'],
            'records': records, 'summary': {'record_count': len(records),
                'kinds': dict(Counter(r['kind'] for r in records)),
                'statuses': dict(Counter(r['status'] for r in records)),
                'cross_file_dependency_candidates': sum('cross_file_dependency_candidate' in r['facets'] for r in records),
                'semantic_verified_count': 0, 'execution_observed_count': 0}}
