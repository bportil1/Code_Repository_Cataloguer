"""Conservative cross-file ATLAS candidate matching over one reviewed group.

This is not a language linker. Only explicit typed reference rules can generate
cross-file candidates; file-scope declarations are potential targets, not
verified exports. Local candidates (even inaccessible structural candidates)
prevent fallback. No source is read or parsed a second time here.
"""
from collections import Counter, defaultdict

from .language_providers._atlas_engine.semantics import FILE_SCOPE_ID

POLICY = 'file_scope_typed_candidates@1'
SCHEMA = 'code-analyzer.atlas.group-candidates@1'


def _endpoint(row, record, id_key):
    return {'source_id': row['source_id'], 'path': row['path'],
            'source_sha256': row['source_sha256'], 'local_id': record[id_key],
            'statement_id': record['statement_id'], 'name': record['name'],
            'normalized_name': record['normalized_name'], 'scope_id': record['scope_id'],
            'span': record['span'], 'kind': record.get('kind', record.get('kind_hint')),
            'recognition': record['recognition'], 'semantic_status': 'unverified'}


def resolve_group_candidates(files, *, complete):
    """Retain all candidates, including ambiguity, and explain skipped references.

    Partial coverage is not evidence of absence or uniqueness. Results never
    leave the analyzed scope and exclude stale/failed files from both ends.
    """
    by_name = defaultdict(lambda: defaultdict(list))
    analyzed = []
    for row in files:
        if row['status'] != 'analyzed' or row['language'] != 'atlas':
            continue
        artifact = row['analysis']['snapshot']['provider_artifact']
        analyzed.append((row, artifact))
        for symbol in artifact['symbols']:
            if symbol['scope_id'] != FILE_SCOPE_ID:
                continue
            endpoint = _endpoint(row, symbol, 'symbol_id')
            endpoint.update(declaration_head=symbol['declaration_head'],
                            has_source_diagnostics=symbol['has_source_diagnostics'])
            by_name[(symbol['kind'], symbol['normalized_name'])][row['source_id']].append(endpoint)
    outcomes, dependencies = [], {}
    counts = Counter()
    for row, artifact in analyzed:
        for ref in artifact['references']:
            source = _endpoint(row, ref, 'reference_id')
            source.update(introducer=ref['introducer'], introducer_span=ref['introducer_span'])
            targets = []
            if ref['recognition'] != 'opt_in_reference_introducer' or not ref['kind_hint']:
                status = 'ineligible'
            elif ref['resolution'] != 'unresolved' or ref['file_candidate_ids']:
                status = 'local_candidates_present'
            else:
                for sid, records in by_name.get((ref['kind_hint'], ref['normalized_name']), {}).items():
                    if sid != row['source_id']:
                        targets.extend(records)
                if not complete:
                    status = 'partial_candidates' if targets else 'partial_unresolved'
                elif not targets:
                    status = 'unresolved'
                else:
                    status = 'unique_candidate' if len(targets) == 1 else 'ambiguous'
            outcome = {'reference': source, 'status': status, 'local_resolution': ref['resolution'],
                       'local_candidate_ids': ref['file_candidate_ids'], 'targets': targets,
                       'semantic_status': 'unverified', 'execution_semantics': 'unknown'}
            outcomes.append(outcome)
            counts[status] += 1
            # Aggregate directional file pairs without implying actual imports,
            # visibility, execution, or a dependency independent of evidence.
            for target in targets:
                key = (source['source_id'], target['source_id'])
                if key not in dependencies:
                    dependencies[key] = {'source_id': key[0], 'source_path': source['path'],
                                         'target_id': key[1], 'target_path': target['path'],
                                         'candidate_edge_count': 0, 'outcomes': Counter(),
                                         'semantic_status': 'unverified'}
                dep = dependencies[key]
                dep['candidate_edge_count'] += 1
                dep['outcomes'][status] += 1
    return {'schema': SCHEMA, 'policy': POLICY, 'coverage': 'complete' if complete else 'partial',
            'references': outcomes, 'file_dependencies': list(dependencies.values()),
            'summary': {**{status: counts[status] for status in ('unique_candidate', 'ambiguous', 'unresolved',
                'partial_candidates', 'partial_unresolved', 'local_candidates_present', 'ineligible')},
                'reference_count': len(outcomes), 'candidate_edge_count': sum(len(r['targets']) for r in outcomes),
                'file_dependency_count': len(dependencies), 'semantic_verified_count': 0}}
