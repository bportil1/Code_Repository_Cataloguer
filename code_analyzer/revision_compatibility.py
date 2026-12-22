"""Inspect retained provider revisions against locally supported contracts.

Compatibility describes declared versions. It does not reparse, migrate or
establish behavioral equivalence between implementations.
"""
from collections import Counter

from .language_providers.contracts import CONTRACT_VERSION, SYNTAX_TREE_SCHEMA
from .language_providers.navigation import NAVIGATION_SCHEMA
from .language_providers.atlas_provider import AtlasLanguageProvider
from .language_providers.python_provider import PythonLanguageProvider
from .language_providers._atlas_engine.standard_profiles import STANDARD_PROFILES

SCHEMA = 'code-analyzer.revision-compatibility@1'
GRAPH_SCHEMA = 'pah-shared.graph-view@1'


def inspect_revision_compatibility(group):
    providers = {p.descriptor.provider_id: p.descriptor for p in (AtlasLanguageProvider(), PythonLanguageProvider())}
    rows = []
    for file in group['files']:
        findings = []
        def finding(code, severity='incompatible', **details):
            findings.append({'code':code, 'severity':severity, **details})

        if file['status'] != 'analyzed':
            rows.append({'source_id':file['source_id'], 'path':file['path'], 'status':'unavailable', 'findings':[]})
            continue
        response = file['analysis']
        snapshot = response['snapshot']
        artifact = snapshot.get('provider_artifact', {})
        for field, expected in (('schema', NAVIGATION_SCHEMA), ('provider_contract', CONTRACT_VERSION)):
            if snapshot.get(field) != expected:
                finding('unsupported_' + field, observed=snapshot.get(field), supported=expected)
        descriptor = providers.get(snapshot.get('provider_id'))
        if descriptor is None:
            finding('unknown_provider', observed=snapshot.get('provider_id'))
        elif descriptor.language != snapshot.get('language') or descriptor.language != file['language']:
            finding('provider_language_mismatch')
        tree = artifact.get('structural_ast', {})
        if tree.get('schema') != SYNTAX_TREE_SCHEMA:
            finding('unsupported_syntax_tree', observed=tree.get('schema'), supported=SYNTAX_TREE_SCHEMA)
        if file['language'] == 'atlas' and artifact.get('schema') != 'code-analyzer.atlas.analysis@1':
            finding('unsupported_atlas_artifact', observed=artifact.get('schema'))
        config = artifact.get('configuration', {})
        profile = config.get('standard_profile')
        if profile is not None and not isinstance(profile, dict):
            finding('invalid_profile_metadata')
            profile = None
        lexer_profile = config.get('lexer', {}).get('standard_profile')
        profile_id = profile.get('id') if isinstance(profile, dict) else None
        if lexer_profile != profile_id:
            finding('profile_identity_mismatch', lexer=lexer_profile, metadata=profile_id)
        if profile_id:
            supported = STANDARD_PROFILES.get(profile_id)
            revision = profile.get('profile_revision')
            if supported is None:
                finding('unsupported_standard_profile', observed=profile_id)
            elif type(revision) is not int:
                finding('missing_profile_revision', severity='review', profile=profile_id)
            elif revision != supported.revision:
                finding('profile_revision_differs', severity='review', profile=profile_id,
                        observed=revision, supported=supported.revision)

        base = response.get('ast_graph_view', {}).get('source_revision')
        if not base:
            finding('missing_ast_revision')
        for name in ('ast_graph_view', 'source_sequence_view', 'graph_view', 'overview_graph_view', 'program_graph_view'):
            view = response.get(name)
            if view is None:
                continue
            if view.get('schema') != GRAPH_SCHEMA:
                finding('unsupported_graph_schema', view=name, observed=view.get('schema'))
            if view.get('source_revision') != base:
                finding('view_revision_mismatch', view=name)
        for name, view in response.get('semantic_graph_views', {}).items():
            if view.get('schema') != GRAPH_SCHEMA:
                finding('unsupported_graph_schema', view='semantic:' + name, observed=view.get('schema'))
            if view.get('source_revision') != base:
                finding('view_revision_mismatch', view='semantic:' + name)
        flow = artifact.get('control_flow')
        flow_view = response.get('control_flow_view')
        if bool(flow) != bool(flow_view):
            finding('control_flow_presence_mismatch')
        elif flow and flow_view:
            if flow_view.get('schema') != GRAPH_SCHEMA:
                finding('unsupported_graph_schema', view='control_flow_view', observed=flow_view.get('schema'))
            if flow.get('source_revision') != base or flow.get('analysis_revision') != flow_view.get('source_revision'):
                finding('control_flow_revision_mismatch')
        severity = {f['severity'] for f in findings}
        status = 'incompatible' if 'incompatible' in severity else 'review_required' if severity else 'declared_compatible'
        rows.append({'source_id':file['source_id'], 'path':file['path'], 'provider_id':snapshot.get('provider_id'),
                     'standard_profile':profile_id, 'profile_revision':profile.get('profile_revision') if profile else None,
                     'status':status, 'findings':findings})

    return {'schema':SCHEMA, 'analysis_revision':group['analysis_revision'], 'files':rows,
            'status_counts':dict(sorted(Counter(r['status'] for r in rows).items())),
            'behavioral_equivalence_verified':False, 'migration_performed':False,
            'limitations':['Compares declared schemas and profile revisions.',
                           'Matching versions do not establish behavioral equivalence.',
                           'Source freshness is reported separately.']}


def inspect_retained_compatibility(index, revision, *, snapshot_id, allow_historical=False):
    from .provider_index import _revision
    from .source_index import SourceIndexError
    _revision(snapshot_id)
    loaded = index.load_group_snapshot(revision, allow_historical=allow_historical)
    if loaded['analysis_snapshot']['snapshot_id'] != snapshot_id:
        raise SourceIndexError('Requested snapshot identity differs from retained revision')
    return {**inspect_revision_compatibility(loaded['group']), 'snapshot_id':snapshot_id,
            'source_status':loaded['status'], 'snapshot_integrity_verified':loaded['integrity_verified']}
