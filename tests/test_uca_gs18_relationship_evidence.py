"""Normalized evidence is not a linker or execution trace."""
from copy import deepcopy
import json
import sqlite3

import pytest

from code_analyzer import CodeAnalyzer
from code_analyzer.group_analysis import analyze_source_group
from code_analyzer.language_providers.inventory import resolve_source_scope
from code_analyzer.source_index import SourceIndex, SourceIndexError


def analyze(root, language, dialect=None):
    scope = resolve_source_scope(root, {'mode': 'repository', 'language': language})
    request = {'scope': scope['scope'], 'selection_id': scope['selection_id']}
    if dialect is not None:
        request['dialect'] = dialect
    return analyze_source_group(root, request)


def inventory(result):
    evidence = result['relationship_evidence']
    assert evidence['analysis_revision'] == result['analysis_revision']
    assert evidence['summary']['record_count'] == len(evidence['records'])
    assert len({r['id'] for r in evidence['records']}) == len(evidence['records'])
    assert all(r['semantic_status'] == 'unverified' and not r['execution_observed'] for r in evidence['records'])
    for r in evidence['records']:
        for ep in [r['source'], *r['targets']]:
            graph = result['graphs'][ep['lens']]
            mapping = next(m for m in graph['evidence'] if m['id'] == ep['graph_node_id'])
            assert (mapping['source_id'], mapping['local_id']) == (ep['source_id'], ep['local_id'])
    return evidence['records']


def test_python_occurrences_do_not_claim_binding(tmp_path):
    (tmp_path / 'a.py').write_text('import os as operating, sys\nfrom .tools import helper as h\ndef f(x):\n    if x:\n        return operating.getcwd()\n    return h(x)\n')
    result = analyze(tmp_path, 'python')
    records = inventory(result)
    calls = [r for r in records if r['kind'] == 'call']
    assert len(calls) == 2
    assert {r['targets'][0]['name'] for r in calls} == {'getcwd', 'h'}
    assert all(r['status'] == 'syntax_target_only' and not r['detail']['binding_resolved'] for r in calls)
    imports = [r['detail'] for r in records if r['kind'] == 'dependency']
    assert {(r['module'], r['imported_name'], r['level'], r['alias']) for r in imports} == {
        ('os','os',0,'operating'), ('sys','sys',0,None), ('tools','helper',1,'h')}
    assert any(r['kind'] == 'declaration' for r in records)
    assert any(r['kind'] == 'reference' and r['detail']['context'] == 'Load' for r in records)
    flow = [r for r in records if r['kind'] == 'control_transfer']
    assert flow and all(r['source']['lens'] == 'control_flow_view' for r in flow)
    assert any(r['detail']['edge']['kind'] == 'return' for r in flow)
    assert result['relationship_evidence'] == analyze(tmp_path, 'python')['relationship_evidence']
    assert json.loads(json.dumps(result['relationship_evidence'])) == result['relationship_evidence']


def test_atlas_retains_all_alternatives_and_resource_candidates(tmp_path):
    (tmp_path / 'main.as').write_text('CALL alpha$CALL missing$DECLARE RESOURCE meter$MEASURE USING meter$')
    for name in ['a.as','b.as']:
        (tmp_path / name).write_text('PROCEDURE alpha$END PROCEDURE$')
    dialect = {'symbols': {'profile': 'illustrative'}, 'block_rules': [{'opener':'PROCEDURE','closer':'END PROCEDURE'}]}
    result = analyze(tmp_path, 'atlas', dialect)
    records = inventory(result)
    calls = {r['source']['name']:r for r in records if r['kind'] == 'call'}
    assert calls['alpha']['status'] == 'ambiguous'
    assert {t['path'] for t in calls['alpha']['targets']} == {'a.as','b.as'}
    assert 'cross_file_dependency_candidate' in calls['alpha']['facets']
    assert calls['missing']['status'] == 'unresolved' and not calls['missing']['targets']
    assert any(r['kind'] == 'resource_association' and r['targets'] for r in records)
    assert result['relationship_evidence']['summary']['cross_file_dependency_candidates'] == 1


def test_index_pagination_freshness_and_tamper(tmp_path):
    source = tmp_path / 'a.py'; source.write_text('f()\ng()\n')
    result = analyze(tmp_path, 'python'); revision = result['analysis_revision']
    index = SourceIndex(tmp_path)
    assert index.record_group(result)['relationships'] == len(inventory(result))
    first = index.lookup_relationships(revision, kind='call', limit=1)
    second = index.lookup_relationships(revision, kind='call', limit=1, offset=1)
    assert first['total'] == second['total'] == 2
    assert first['items'][0]['id'] != second['items'][0]['id']
    assert CodeAnalyzer(tmp_path).lookup_relationship_evidence(revision, kind='call', path='a.py')['total'] == 2
    tampered = deepcopy(result); tampered['relationship_evidence']['records'][0]['semantic_status'] = 'verified'
    with pytest.raises(SourceIndexError, match='differs'):
        index.record_group(tampered)
    assert index.lookup_relationships(revision, kind='call', limit=1) == first
    # Legacy catalog rebuild cannot erase normalized relationship evidence.
    CodeAnalyzer(tmp_path).lookup_symbols(text='f')
    assert index.lookup_relationships(revision, kind='call', limit=1) == first
    source.write_text('h()\ng()\n')
    with pytest.raises(SourceIndexError, match='stale'):
        index.lookup_relationships(revision)
    old = index.lookup_relationships(revision, kind='call', allow_historical=True)
    assert old['status']['state'] == 'stale' and old['total'] == 2
    with sqlite3.connect(index.path) as conn:
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []


def test_partial_group_marks_scope_and_failed_file(tmp_path, monkeypatch):
    (tmp_path / 'main.as').write_text('CALL alpha$')
    (tmp_path / 'a.as').write_text('PROCEDURE alpha$END PROCEDURE$')
    (tmp_path / 'invalid.as').write_text('END$')
    from code_analyzer import group_analysis
    original = group_analysis.atlas_syntax_response
    def fail_one(path, root, config):
        if path == 'invalid.as':
            raise ValueError('simulated unreadable source')
        return original(path, root, config)
    monkeypatch.setattr(group_analysis, 'atlas_syntax_response', fail_one)
    result = analyze(tmp_path, 'atlas', {'symbols': {'profile': 'illustrative'}})
    evidence = result['relationship_evidence']
    assert evidence['scope_coverage'] == 'partial'
    assert any(f['status'] == 'failed' for f in evidence['file_coverage'])
    [call] = [r for r in inventory(result) if r['kind'] == 'call']
    assert call['status'] == 'partial_candidates' and len(call['targets']) == 1
    index = SourceIndex(tmp_path); index.record_group(result)
    with pytest.raises(SourceIndexError, match='partial'):
        index.lookup_relationships(result['analysis_revision'])
    assert index.lookup_relationships(result['analysis_revision'], allow_historical=True)['scope_coverage'] == 'partial'


def test_no_arbitrary_occurrence_limit(tmp_path):
    (tmp_path / 'a.py').write_text('f()\n' * 5101)
    result = analyze(tmp_path, 'python'); index = SourceIndex(tmp_path)
    assert result['relationship_evidence']['summary']['kinds']['call'] == 5101
    index.record_group(result)
    page = index.lookup_relationships(result['analysis_revision'], kind='call', offset=5100, limit=100)
    assert page['total'] == 5101 and len(page['items']) == 1
