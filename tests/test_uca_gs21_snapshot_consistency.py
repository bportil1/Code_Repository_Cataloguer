"""Snapshot, indexed evidence, metrics and diagnostics share one revision."""
import sqlite3

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.group_analysis import analyze_and_index_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError


def setup_group(root, language='python'):
    if language == 'python':
        (root/'a.py').write_text('def f():\n    return g()\n')
        (root/'b.py').write_text('def invalid(')
        options = {}
    else:
        (root/'a.as').write_text('CALL A$')
        (root/'b.as').write_text('PROCEDURE A$')
        options = {'dialect': {'symbols': {'profile': 'illustrative'}}}
    scope = resolve_source_scope(root, {'mode':'repository', 'language':language})
    index = SourceIndex(root)
    group = analyze_and_index_group(index, {'scope':scope['scope'], 'selection_id':scope['selection_id'], **options})
    assert group['source_index']['state'] == 'indexed'
    return index, group


def audit(index, group, **params):
    return index.audit_group_snapshot(group['analysis_revision'], snapshot_id=group['analysis_snapshot']['snapshot_id'], **params)


@pytest.mark.parametrize('language', ['python', 'atlas'])
def test_audit_and_selected_graph_records(tmp_path, language):
    index, group = setup_group(tmp_path, language)
    rev = group['analysis_revision']
    result = CodeAnalyzer(tmp_path).audit_analysis_snapshot(rev, snapshot_id=group['analysis_snapshot']['snapshot_id'])
    assert result['index_consistent'] and result['status']['state'] == 'current'
    assert result['checked_rows']['provider_nodes'] == group['source_index']['nodes']
    assert result['checked_rows']['provider_edges'] == group['source_index']['edges']
    assert result['metrics']['relationship_count'] == group['source_index']['relationships']
    for lens, entry in [('system',group['system_graph']), *group['graphs'].items()]:
        for kind in ('node','edge'):
            records = entry['graph_view'][kind+'s']
            assert result['metrics']['graphs'][lens][kind+'s'] == len(records)
            if records:
                selected = audit(index, group, selection={'lens':lens,'kind':kind,'id':records[-1]['id']})['selection']
                assert selected['record'] == records[-1]
                if lens == 'system':
                    assert selected['indexed_record'] is None and selected['index_basis'] == 'derived_file_overview'
                else:
                    assert selected['indexed_record']['evidence']['mapping'] == selected['mapping']
    if language == 'python':
        d = result['diagnostics']['items'][0]
        assert d['path'] == 'b.py' and d['ordinal'] == 0
        assert d['diagnostic']['code'] == 'PYTHON_SYNTAX_ERROR'
        assert result['metrics']['diagnostics']['total'] == 1


@pytest.mark.parametrize('statement,table', [
    ("UPDATE provider_files SET diagnostics_json='[]' WHERE path='b.py'", 'provider_files'),
    ("UPDATE provider_nodes SET name='changed'", 'provider_nodes'),
    ("UPDATE provider_edges SET evidence_json='{}'", 'provider_edges'),
    ("UPDATE provider_relationships SET evidence_json='{}'", 'provider_relationships'),
    ("DELETE FROM provider_relationship_targets", 'provider_relationship_targets'),
    ("DELETE FROM provider_relationship_facets", 'provider_relationship_facets'),
    ("UPDATE provider_revisions SET configuration_json='{}'", 'revision configuration'),
])
def test_exact_index_disagreement_is_rejected(tmp_path, statement, table):
    index, group = setup_group(tmp_path, "atlas" if table == "provider_relationship_facets" else "python")
    with sqlite3.connect(index.path) as conn:
        conn.execute(statement)
    # Retained snapshot remains valid; the independently materialized index does not.
    assert index.load_group_snapshot(group['analysis_revision'])['integrity_verified']
    with pytest.raises(SourceIndexError, match=table):
        audit(index, group)


def test_missing_node_and_stale_source(tmp_path):
    index, group = setup_group(tmp_path)
    (tmp_path/'a.py').write_text('h()\n')
    with pytest.raises(SourceIndexError, match='stale'):
        audit(index, group)
    result = audit(index, group, allow_historical=True)
    assert result['status']['state'] == 'stale' and result['index_consistent']
    with sqlite3.connect(index.path) as conn:
        conn.execute('DELETE FROM provider_nodes')
    with pytest.raises(SourceIndexError, match='provider_nodes'):
        audit(index, group, allow_historical=True)


def test_wrong_identity_or_selection(tmp_path):
    index, group = setup_group(tmp_path)
    with pytest.raises(SourceIndexError, match='identity'):
        index.audit_group_snapshot(group['analysis_revision'], snapshot_id='0'*64)
    with pytest.raises(ValueError, match='absent'):
        audit(index, group, selection={'lens':'system','kind':'node','id':'unknown'})
    with pytest.raises(ValueError, match='Invalid graph selection'):
        audit(index, group, selection={'lens':'system','kind':'file','id':'unknown'})


def test_diagnostic_pages_are_complete_and_revision_bound(tmp_path):
    for i in range(105):
        (tmp_path/f'{i:03}.py').write_text('def invalid(')
    scope = resolve_source_scope(tmp_path, {'mode':'repository','language':'python'})
    index = SourceIndex(tmp_path)
    group = analyze_and_index_group(index, {'scope':scope['scope'], 'selection_id':scope['selection_id']})
    a = audit(index, group); b = audit(index, group, diagnostic_offset=100)
    assert a['metrics'] == b['metrics']
    assert a['diagnostics']['total'] == b['diagnostics']['total'] == 105
    assert len(a['diagnostics']['items']) == 100 and len(b['diagnostics']['items']) == 5
    assert len({d['source_id'] for d in a['diagnostics']['items']+b['diagnostics']['items']}) == 105


def test_partial_snapshot_requires_explicit_access(tmp_path):
    (tmp_path/'good.py').write_text('f()\n')
    (tmp_path/'bad.py').write_bytes(b'# coding: no_such_encoding\n')
    scope = resolve_source_scope(tmp_path, {'mode':'repository','language':'python'})
    index = SourceIndex(tmp_path)
    group = analyze_and_index_group(index, {'scope':scope['scope'], 'selection_id':scope['selection_id']})
    with pytest.raises(SourceIndexError, match='partial'):
        audit(index, group)
    result = audit(index, group, allow_historical=True)
    assert result['status']['state'] == 'partial' and result['metrics']['files']['failed'] == 1
    assert result['metrics']['graphs']['system']['nodes'] == 2


def test_large_graph_audit_has_no_record_ceiling(tmp_path):
    (tmp_path/'a.py').write_text(''.join(f'x{i} = {i}\n' for i in range(1100)))
    scope = resolve_source_scope(tmp_path, {'mode':'repository','language':'python'})
    index = SourceIndex(tmp_path)
    group = analyze_and_index_group(index, {'scope':scope['scope'], 'selection_id':scope['selection_id']})
    result = audit(index, group)
    assert result['checked_rows']['provider_nodes'] > 5100
    assert result['checked_rows']['provider_nodes'] == group['source_index']['nodes']
    assert result['checked_rows']['provider_edges'] == group['source_index']['edges']
