"""IEEE 716-1989 reviewed-group GLOBAL/EXTERNAL candidate associations.

Sections 6.3.4.1, 6.7 and 15.5. Group membership is not proof of a complete
ATLAS test program or INCLUDE visibility. No implicit name fallback, type or
parameter validation, source rereads, execution or external access.
"""
from collections import Counter, defaultdict

from .atlas_group_resolution import SCHEMA

POLICY = 'ieee716_1989_explicit_external_candidates@1'
_STATUSES = ('unique_candidate', 'ambiguous', 'unresolved', 'partial_candidates',
             'partial_unresolved', 'local_candidates_present', 'ineligible', 'kind_mismatch')


def _endpoints(row):
    artifact = row['analysis']['snapshot']['provider_artifact']
    evidence = artifact['standard_symbol_evidence']
    scopes = {s['id']: s for s in evidence['scopes']}
    units = {u['open_statement_id']: u for u in artifact['standard_outer_grammar']['units']}
    procedures = {b['open_statement_id']: b for b in artifact['standard_control_grammar']['blocks']
                  if b['kind'] == 'procedure'}
    declarations = {d['statement_id']: d for d in evidence['declarations']}
    nodes = {n['id']: n for n in artifact['graph']['nodes']}
    for symbol in evidence['symbols']:
        if symbol['attribute'] not in ('GLOBAL', 'EXTERNAL'):
            continue
        scope = scopes[symbol['scope_id']]
        unit = units.get(scope['unit_open_statement_id'], {})
        node = nodes[symbol['id']]
        name = node['name']
        key = name[1:-1].replace(' ', '')[:16]
        declaration = declarations.get(symbol['statement_id'], {})
        block = procedures.get(symbol['statement_id'], {})
        eligible = (symbol['status'] in ('declaration_candidate', 'duplicate_in_scope')
                    and scope['kind'] in ('program', 'module')
                    and unit.get('status') == 'paired_boundaries_body_pending'
                    and bool(key) and (block.get('status') == 'paired_envelopes_body_pending'
                        if symbol['kind'] == 'procedure' else
                        declaration.get('status') == 'declaration_envelope_pending_payload'))
        yield {'source_id': row['source_id'], 'path': row['path'],
               'source_sha256': row['source_sha256'], 'local_id': symbol['id'],
               'statement_id': symbol['statement_id'], 'name': name,
               'normalized_name': key, 'scope_id': symbol['scope_id'],
               'span': symbol['label_span'], 'kind': symbol['kind'],
               'attribute': symbol['attribute'], 'recognition': 'ieee_explicit_external_global',
               'semantic_status': 'unverified', 'eligible': eligible,
               'declaration_status': symbol['status']}


def resolve_standard_group(files, *, complete):
    """Retain all eligible identity alternatives and incompatible kinds.

    Local matches are never silently overridden. Candidate uniqueness is only
    within reviewed source evidence, not the set of all linked ATLAS modules.
    """
    globals_by_name = defaultdict(list)
    externals = []
    for row in files:
        if row['status'] != 'analyzed' or row['language'] != 'atlas':
            continue
        for endpoint in _endpoints(row):
            if endpoint['attribute'] == 'GLOBAL' and endpoint['eligible']:
                globals_by_name[endpoint['normalized_name']].append(endpoint)
            elif endpoint['attribute'] == 'EXTERNAL':
                externals.append(endpoint)
    outcomes, dependencies, counts = [], {}, Counter()
    for source in externals:
        targets, conflicts, local = [], [], []
        if not source['eligible']:
            status = 'ineligible'
        else:
            for target in globals_by_name.get(source['normalized_name'], []):
                if target['source_id'] == source['source_id']:
                    local.append(target)
                elif target['kind'] != source['kind']:
                    conflicts.append(target)
                else:
                    targets.append(target)
            if local:
                # Preserve remote evidence but do not project a fallback edge.
                status = 'local_candidates_present'
            elif not complete:
                status = 'partial_candidates' if targets else 'partial_unresolved'
            elif len(targets) + len(conflicts) > 1:
                status = 'ambiguous'
            elif conflicts:
                status = 'kind_mismatch'
            elif targets:
                status = 'unique_candidate'
            else:
                status = 'unresolved'
        suppressed = targets if local else []
        targets = [] if local else targets
        outcome = {'reference': source, 'status': status,
                   'local_resolution': 'local_candidates_present' if local else 'unresolved',
                   'local_candidate_ids': [t['local_id'] for t in local],
                   'local_candidates': local, 'suppressed_remote_candidates': suppressed,
                   'incompatible_kind_candidates': conflicts, 'targets': targets,
                   'semantic_status': 'unverified', 'execution_semantics': 'unknown',
                   'membership_verified': False, 'type_or_signature_verified': False,
                   'sections': ['6.3.4.1', '6.7', '15.5']}
        outcomes.append(outcome)
        counts[status] += 1
        for target in targets:
            key = (source['source_id'], target['source_id'])
            dep = dependencies.setdefault(key, {'source_id': key[0], 'source_path': source['path'],
                'target_id': key[1], 'target_path': target['path'], 'candidate_edge_count': 0,
                'outcomes': Counter(), 'semantic_status': 'unverified'})
            dep['candidate_edge_count'] += 1
            dep['outcomes'][status] += 1
    return {'schema': SCHEMA, 'policy': POLICY, 'coverage': 'complete' if complete else 'partial',
            'limitations': ['Reviewed scope is not verified program membership or INCLUDE visibility.',
                            'Only explicit GLOBAL/EXTERNAL identity candidates; no implicit cross-file resolution.',
                            'Type and signature compatibility, preamble ordering and execution remain unverified.'],
            'references': outcomes, 'file_dependencies': list(dependencies.values()),
            'summary': {**{status: counts[status] for status in _STATUSES},
                        'reference_count': len(outcomes),
                        'candidate_edge_count': sum(len(r['targets']) for r in outcomes),
                        'file_dependency_count': len(dependencies), 'semantic_verified_count': 0}}
